"""Asynchronous, paginated Qt table model for listing records."""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, cast

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QRunnable,
    Qt,
    QThreadPool,
    Signal,
)

from housing_hunter.listings.repository import ListingQuery, ListingRecord, ListingRepository

logger = logging.getLogger(__name__)
_EMPTY_INDEX = QModelIndex()

COLUMN_HEADERS = (
    "Hyra",
    "Område",
    "Adress",
    "Rum",
    "Yta",
    "Uthyrningsform",
    "Hyresvärd",
    "Telefon",
    "E-post",
    "Publiceringsdatum",
    "Kötid",
    "Ansökningsstatus",
    "Originalannons",
    "Senast kontrollerad",
)

CONTRACT_LABELS = {
    "first_hand": "Förstahand",
    "second_hand": "Andrahand",
    "unknown": "Okänt",
}

STATUS_LABELS = {
    "new": "Ny",
    "active": "Aktiv",
    "unverified": "Overifierad",
    "contact_required": "Kontakt krävs",
    "application_prepared": "Ansökan förberedd",
    "applied": "Ansökt",
    "no_longer_available": "Inte längre tillgänglig",
    "rejected": "Avböjd",
    "archived": "Arkiverad",
}


class _WorkerSignals(QObject):
    completed = Signal(int, object, int)
    failed = Signal(int, str)


class _ListingFetchWorker(QRunnable):
    def __init__(self, request_id: int, repository: ListingRepository, query: ListingQuery) -> None:
        super().__init__()
        self.request_id = request_id
        self.repository = repository
        self.query = query
        self.signals = _WorkerSignals()

    def run(self) -> None:
        try:
            rows, total = self.repository.fetch_page(self.query)
        except Exception:
            logger.exception("Could not load listing page %s", self.query.page)
            self.signals.failed.emit(
                self.request_id, "Annonserna kunde inte hämtas från databasen."
            )
        else:
            self.signals.completed.emit(self.request_id, rows, total)


class ListingTableModel(QAbstractTableModel):
    """Qt model that fetches bounded pages on a worker thread."""

    rows_loaded = Signal(int, int, int)
    load_failed = Signal(int, str)

    def __init__(
        self,
        repository: ListingRepository,
        *,
        query: ListingQuery | None = None,
        page_size: int = 200,
        thread_pool: QThreadPool | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.repository = repository
        self.query = query or ListingQuery(page_size=page_size)
        self.thread_pool = thread_pool or QThreadPool.globalInstance()
        self._rows: list[ListingRecord] = []
        self._total = 0
        self._request_id = 0
        self._workers: dict[int, _ListingFetchWorker] = {}
        self.is_loading = False

    def rowCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex = _EMPTY_INDEX
    ) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(  # noqa: N802
        self, parent: QModelIndex | QPersistentModelIndex = _EMPTY_INDEX
    ) -> int:
        return 0 if parent.isValid() else len(COLUMN_HEADERS)

    def headerData(  # noqa: N802
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(COLUMN_HEADERS):
            return COLUMN_HEADERS[section]
        if orientation == Qt.Orientation.Vertical:
            return str(self.query.page * self.query.page_size + section + 1)
        return None

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if not index.isValid() or not (0 <= index.row() < len(self._rows)):
            return None
        record = self._rows[index.row()]
        column = index.column()
        if role == Qt.ItemDataRole.UserRole:
            return record.id
        if role == Qt.ItemDataRole.ToolTipRole:
            return self._tooltip(record, column)
        if role == Qt.ItemDataRole.TextAlignmentRole and column in {0, 3, 4}:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        return self._display_value(record, column)

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        if not 0 <= column < len(COLUMN_HEADERS):
            return
        self.query = ListingQuery(
            search_text=self.query.search_text,
            area=self.query.area,
            status=self.query.status,
            match_classification=self.query.match_classification,
            page=0,
            page_size=self.query.page_size,
            sort_column=column,
            descending=order == Qt.SortOrder.DescendingOrder,
        )
        self.reload()

    def set_filters(self, *, search_text: str, area: str, status: str | None) -> None:
        """Apply server-side filters and return to the first result page."""
        self.query = ListingQuery(
            search_text=search_text,
            area=area,
            status=status,
            match_classification=self.query.match_classification,
            page=0,
            page_size=self.query.page_size,
            sort_column=self.query.sort_column,
            descending=self.query.descending,
        )
        self.reload()

    def set_page(self, page: int) -> None:
        if page < 0:
            return
        self.query = ListingQuery(
            search_text=self.query.search_text,
            area=self.query.area,
            status=self.query.status,
            match_classification=self.query.match_classification,
            page=page,
            page_size=self.query.page_size,
            sort_column=self.query.sort_column,
            descending=self.query.descending,
        )
        self.reload()

    def reload(self) -> None:
        """Request a page asynchronously, discarding results from stale queries."""
        self._request_id += 1
        request_id = self._request_id
        self.is_loading = True
        worker = _ListingFetchWorker(request_id, self.repository, self.query)
        self._workers[request_id] = worker
        worker.signals.completed.connect(self._on_completed)
        worker.signals.failed.connect(self._on_failed)
        self.thread_pool.start(worker)

    def record_at(self, row: int) -> ListingRecord | None:
        return self._rows[row] if 0 <= row < len(self._rows) else None

    @property
    def total_records(self) -> int:
        return self._total

    def _on_completed(self, request_id: int, rows: object, total: int) -> None:
        self._workers.pop(request_id, None)
        if request_id != self._request_id:
            return
        self.beginResetModel()
        self._rows = cast(list[ListingRecord], rows)
        self._total = total
        self.endResetModel()
        self.is_loading = False
        self.rows_loaded.emit(self.query.page, self._total, len(self._rows))

    def _on_failed(self, request_id: int, message: str) -> None:
        self._workers.pop(request_id, None)
        if request_id != self._request_id:
            return
        self.is_loading = False
        self.load_failed.emit(self.query.page, message)

    @staticmethod
    def _display_value(record: ListingRecord, column: int) -> str:
        if column == 0:
            if record.total_cost_verified and record.total_cost_sek is not None:
                return f"{record.total_cost_sek:,} kr/mån".replace(",", " ")
            if record.base_rent_sek is not None:
                return f"Från {record.base_rent_sek:,} kr · total okänd".replace(",", " ")
            return "Okänd"
        if column == 1:
            return record.area or "Okänt"
        if column == 2:
            return record.address or "Okänd"
        if column == 3:
            return f"{record.rooms} rum" if record.rooms is not None else "Okänt"
        if column == 4:
            return (
                f"{record.living_area_sqm:g} m²" if record.living_area_sqm is not None else "Okänt"
            )
        if column == 5:
            return CONTRACT_LABELS.get(record.contract_type or "", "Okänt")
        if column == 6:
            return record.landlord_name or "Okänd"
        if column == 7:
            return record.phone or "Okänt"
        if column == 8:
            return record.organizational_email or "Okänt"
        if column == 9:
            return ListingTableModel._date_value(record.publication_date)
        if column == 10:
            return record.queue_requirement or "Okänt"
        if column == 11:
            return STATUS_LABELS.get(record.status, record.status)
        if column == 12:
            return "Öppna annons" if record.original_url else "Saknas"
        if column == 13:
            return ListingTableModel._date_value(record.last_verified_at)
        return ""

    @staticmethod
    def _date_value(value: date | datetime | None) -> str:
        if value is None:
            return "Aldrig"
        return value.strftime("%Y-%m-%d")

    @staticmethod
    def _tooltip(record: ListingRecord, column: int) -> str | None:
        if column == 0 and not record.total_cost_verified:
            base = (
                f"Grundhyra: {record.base_rent_sek} kr/mån"
                if record.base_rent_sek
                else "Grundhyra saknas"
            )
            return (
                f"{base}. Total månadskostnad är inte verifierad eftersom "
                "obligatoriska avgifter kan vara okända."
            )
        if column == 12:
            return record.original_url or "Originalannonsens URL saknas."
        if column == 10:
            return record.queue_requirement or "Kökravet har inte verifierats."
        return None
