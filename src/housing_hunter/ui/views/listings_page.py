"""Searchable listing workspace backed by the asynchronous Qt table model."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRunnable, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.models import ListingStatus
from housing_hunter.listings.export import export_csv, export_excel
from housing_hunter.listings.repository import ListingQuery, ListingRecord, ListingRepository
from housing_hunter.listings.review import ListingReviewRecord, ListingReviewService
from housing_hunter.listings.table_model import STATUS_LABELS, ListingTableModel
from housing_hunter.ui.views.listing_review_dialog import ListingReviewDialog

logger = logging.getLogger(__name__)


class _ExportSignals(QObject):
    completed = Signal(int)
    failed = Signal(str)


class _ListingExportWorker(QRunnable):
    def __init__(
        self,
        repository: ListingRepository,
        query: ListingQuery,
        destination: Path,
        extension: str,
    ) -> None:
        super().__init__()
        self.repository = repository
        self.query = query
        self.destination = destination
        self.extension = extension
        self.signals = _ExportSignals()

    def run(self) -> None:
        try:
            count = (
                export_csv(self.repository, self.query, self.destination)
                if self.extension == "csv"
                else export_excel(self.repository, self.query, self.destination)
            )
        except Exception as exc:
            logger.exception("Listing export failed")
            self.signals.failed.emit(str(exc))
        else:
            self.signals.completed.emit(count)


class ListingDetailsDialog(QDialog):
    """Read-only details and source provenance for one listing."""

    def __init__(
        self,
        record: ListingRecord,
        review: ListingReviewRecord | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Annonsdetaljer")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        values = (
            ("Adress", record.address or "Okänd"),
            ("Område", record.area or "Okänt"),
            (
                "Grundhyra",
                f"{record.base_rent_sek} kr/mån" if record.base_rent_sek is not None else "Okänd",
            ),
            (
                "Total kostnad",
                f"{record.total_cost_sek} kr/mån"
                if record.total_cost_verified and record.total_cost_sek is not None
                else "Ej verifierad",
            ),
            ("Rum", str(record.rooms) if record.rooms is not None else "Okänt"),
            (
                "Yta",
                f"{record.living_area_sqm:g} m²" if record.living_area_sqm is not None else "Okänd",
            ),
            ("Uthyrningsform", record.contract_type or "Okänd"),
            ("Hyresvärd", record.landlord_name or "Okänd"),
            ("Telefon", record.phone or "Okänt"),
            ("E-post", record.organizational_email or "Okänt"),
            ("Kötid", record.queue_requirement or "Okänt"),
            ("Ansökningsförfarande", record.application_procedure or "Okänt"),
            ("Status", STATUS_LABELS.get(record.status, record.status)),
            ("Originalannons", record.original_url or "Saknas"),
        )
        for label, value in values:
            field = QLabel(value)
            field.setWordWrap(True)
            field.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(label, field)
        layout.addLayout(form)
        if review is not None:
            explanation = QLabel(
                f"Match: {review.match_classification} · "
                f"poäng: {review.match_score if review.match_score is not None else 'ej beräknad'}"
            )
            explanation.setObjectName("PageTitle")
            layout.addWidget(explanation)
            if review.factor_points:
                score_rows = QFormLayout()
                labels = {
                    "queue_free": "Köfrihet",
                    "rent_vs_budget": "Hyra mot budget",
                    "availability": "Tillgänglighet",
                    "direct_contact": "Direktkontakt",
                    "application_procedure": "Ansökningsväg",
                    "publication_date": "Publiceringsdatum",
                    "landlord_quality": "Hyresvärdsunderlag",
                    "data_quality": "Datakvalitet",
                }
                for key, points in review.factor_points.items():
                    score_rows.addRow(
                        labels.get(key, key),
                        QLabel(f"{points} p · {review.score_reasons.get(key, '')}"),
                    )
                layout.addLayout(score_rows)
            if review.criteria:
                evidence = QLabel("Kriteriegranskning och evidens")
                evidence.setObjectName("SectionTitle")
                layout.addWidget(evidence)
                for key, decision in review.criteria.items():
                    line = QLabel(
                        f"{key}: {decision.result} · {decision.reason}"
                        + (f" · Evidens: {decision.evidence}" if decision.evidence else "")
                    )
                    line.setWordWrap(True)
                    line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                    layout.addWidget(line)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)


class ListingsPage(QWidget):
    """Paged listing table with search, status filter, details, favorites and exports."""

    def __init__(
        self,
        repository: ListingRepository,
        *,
        settings: AppSettings | None = None,
        on_prepare_application: Callable[[str], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.repository = repository
        self.settings = settings or AppSettings()
        self.review_service = ListingReviewService(repository.engine)
        self.on_prepare_application = on_prepare_application
        self.thread_pool = QThreadPool.globalInstance()
        self._export_workers: set[_ListingExportWorker] = set()
        self.model = ListingTableModel(repository, parent=self)
        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(250)
        self._filter_timer.timeout.connect(self._apply_filters)
        self._build_ui()
        self.model.rows_loaded.connect(self._on_rows_loaded)
        self.model.load_failed.connect(self._on_load_failed)
        self.model.reload()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        heading = QLabel("Alla annonser")
        heading.setObjectName("PageTitle")
        root.addWidget(heading)

        filters = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Sök adress, område, hyresvärd eller kontakt")
        self.search_input.setAccessibleName("Sök annonser")
        self.area_input = QLineEdit()
        self.area_input.setPlaceholderText("Område")
        self.area_input.setAccessibleName("Filtrera område")
        self.status_filter = QComboBox()
        self.status_filter.setAccessibleName("Filtrera ansökningsstatus")
        self.status_filter.addItem("Alla statusar", None)
        for status in ListingStatus:
            self.status_filter.addItem(STATUS_LABELS.get(status.value, status.value), status.value)
        self.search_input.textChanged.connect(self._queue_filter)
        self.area_input.textChanged.connect(self._queue_filter)
        self.status_filter.currentIndexChanged.connect(self._queue_filter)
        filters.addWidget(self.search_input, 2)
        filters.addWidget(self.area_input, 1)
        filters.addWidget(self.status_filter)
        root.addLayout(filters)

        actions = QHBoxLayout()
        self.export_csv_button = QPushButton("Exportera CSV")
        self.export_excel_button = QPushButton("Exportera Excel")
        self.export_csv_button.clicked.connect(self._export_csv)
        self.export_excel_button.clicked.connect(self._export_excel)
        actions.addWidget(self.export_csv_button)
        actions.addWidget(self.export_excel_button)
        self.review_button = QPushButton("Granska markerad annons")
        self.review_button.setObjectName("reviewListing")
        self.review_button.setEnabled(False)
        self.review_button.clicked.connect(self._review_selected)
        actions.addWidget(self.review_button)
        actions.addStretch(1)
        self.result_label = QLabel("Hämtar annonser…")
        self.result_label.setObjectName("Muted")
        actions.addWidget(self.result_label)
        root.addLayout(actions)

        self.table = QTableView()
        self.table.setObjectName("ListingsTable")
        self.table.setModel(self.model)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.selectionModel().selectionChanged.connect(self._update_review_button)
        self.table.setWordWrap(False)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.doubleClicked.connect(self._show_selected_details)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setMinimumSectionSize(92)
        self.table.setColumnWidth(0, 165)
        self.table.setColumnWidth(1, 140)
        self.table.setColumnWidth(2, 220)
        root.addWidget(self.table, 1)

        footer = QHBoxLayout()
        self.previous_button = QPushButton("← Föregående")
        self.next_button = QPushButton("Nästa →")
        self.previous_button.clicked.connect(lambda: self.model.set_page(self.model.query.page - 1))
        self.next_button.clicked.connect(lambda: self.model.set_page(self.model.query.page + 1))
        footer.addWidget(self.previous_button)
        footer.addWidget(self.next_button)
        footer.addStretch(1)
        self.page_label = QLabel("Sida 1")
        footer.addWidget(self.page_label)
        root.addLayout(footer)
        self._update_paging()

    def _queue_filter(self, *_args: object) -> None:
        self._filter_timer.start()

    def _apply_filters(self) -> None:
        self.model.set_filters(
            search_text=self.search_input.text(),
            area=self.area_input.text(),
            status=self.status_filter.currentData(),
        )
        self.result_label.setText("Söker…")
        self._update_paging()

    def _on_rows_loaded(self, page: int, total: int, shown: int) -> None:
        self.result_label.setText(f"{total:,} annonser · {shown} på sidan".replace(",", " "))
        self.page_label.setText(f"Sida {page + 1}")
        self._update_paging()

    def _on_load_failed(self, _page: int, message: str) -> None:
        self.result_label.setText(message)
        self._update_paging()

    def _update_paging(self) -> None:
        page = self.model.query.page
        self.previous_button.setEnabled(page > 0 and not self.model.is_loading)
        self.next_button.setEnabled(
            (page + 1) * self.model.query.page_size < self.model.total_records
            and not self.model.is_loading
        )

    def _selected_record(self) -> ListingRecord | None:
        index = self.table.currentIndex()
        return self.model.record_at(index.row()) if index.isValid() else None

    def _show_selected_details(self, *_args: object) -> None:
        record = self._selected_record()
        if record is None:
            return
        detail = self.repository.fetch_detail(record.id)
        if detail is not None:
            ListingDetailsDialog(detail, self.review_service.get(detail.id), self).exec()

    def _context_menu(self, position: QPoint) -> None:
        index = self.table.indexAt(position)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        record = self.model.record_at(index.row())
        if record is None:
            return
        menu = QMenu(self)
        details_action = menu.addAction("Visa detaljer")
        open_action = menu.addAction("Öppna originalannons")
        open_action.setEnabled(bool(record.original_url))
        favorite_action = menu.addAction(
            "Ta bort favorit" if record.is_favorite else "Lägg till favorit"
        )
        status_action = menu.addAction("Ändra arbetsstatus")
        menu.addSeparator()
        prepare_action = menu.addAction("Förbered ansökan")
        prepare_action.setEnabled(self.on_prepare_application is not None)
        if self.on_prepare_application is None:
            prepare_action.setToolTip("Ansökningsflödet är inte anslutet.")
        review_action = menu.addAction("Granska annons och evidens")
        chosen = menu.exec(self.table.viewport().mapToGlobal(position))
        if chosen == details_action:
            self._show_selected_details()
        elif chosen == open_action and record.original_url:
            QDesktopServices.openUrl(QUrl(record.original_url))
        elif chosen == favorite_action:
            if self.repository.set_favorite(record.id, not record.is_favorite):
                self.model.reload()
        elif chosen == status_action:
            labels = list(STATUS_LABELS.values())
            current_label = STATUS_LABELS.get(record.status, record.status)
            choice, accepted = QInputDialog.getItem(
                self, "Ändra arbetsstatus", "Status:", labels, labels.index(current_label), False
            )
            if accepted:
                status = next(key for key, label in STATUS_LABELS.items() if label == choice)
                self.repository.set_status(record.id, status)
                self.model.reload()
        elif chosen == prepare_action and self.on_prepare_application is not None:
            self.on_prepare_application(record.id)
        elif chosen == review_action:
            self._review_record(record)

    def _update_review_button(self, *_args: object) -> None:
        self.review_button.setEnabled(self._selected_record() is not None)

    def _review_selected(self) -> None:
        record = self._selected_record()
        if record is not None:
            self._review_record(record)

    def _review_record(self, record: ListingRecord) -> None:
        review = self.review_service.get(record.id)
        if review is None:
            return
        dialog = ListingReviewDialog(self.review_service, review, self.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.model.reload()
            self.result_label.setText("Annonsgranskningen sparades.")

    def _export_csv(self) -> None:
        self._export("csv")

    def _export_excel(self) -> None:
        self._export("xlsx")

    def _export(self, format_name: str) -> None:
        extension = "csv" if format_name == "csv" else "xlsx"
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Exportera annonser",
            f"annonser.{extension}",
            "CSV (*.csv)" if extension == "csv" else "Excel (*.xlsx)",
        )
        if not destination:
            return
        path = Path(destination)
        if path.suffix.lower() != f".{extension}":
            path = path.with_suffix(f".{extension}")
        self.export_csv_button.setEnabled(False)
        self.export_excel_button.setEnabled(False)
        self.result_label.setText("Exporterar…")
        worker = _ListingExportWorker(self.repository, self.model.query, path, extension)
        self._export_workers.add(worker)
        worker.signals.completed.connect(self._export_completed)
        worker.signals.failed.connect(self._export_failed)
        self.thread_pool.start(worker)

    def _export_completed(self, count: int) -> None:
        self._finish_export()
        self.result_label.setText(f"Exporterade {count} annonser")

    def _export_failed(self, message: str) -> None:
        self._finish_export()
        QMessageBox.critical(self, "Exporten misslyckades", message)

    def _finish_export(self) -> None:
        self._export_workers.clear()
        self.export_csv_button.setEnabled(True)
        self.export_excel_button.setEnabled(True)
