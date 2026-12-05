"""Separate local listing classifications from off-market tips."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableView,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.listings.repository import ListingQuery, ListingRepository
from housing_hunter.listings.table_model import ListingTableModel
from housing_hunter.network.repository import NetworkRepository
from housing_hunter.ui.views.listings_page import ListingDetailsDialog


class OpportunitiesPage(QWidget):
    """Four evidence categories, with off-market tips visually isolated."""

    _BUCKETS = (
        ("Verifierade", "verified", "Alla hårda kriterier har godkänd evidens."),
        ("Ogranskade", "unverified", "Minst ett kriterium saknar tillräcklig evidens."),
        ("Uteslutna", "excluded", "Minst ett hårt kriterium har underkänts."),
    )

    def __init__(
        self,
        listings: ListingRepository,
        network: NetworkRepository,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.listings = listings
        self.network = network
        self.models: dict[str, ListingTableModel] = {}
        self.tables: dict[str, QTableView] = {}
        self.page_labels: dict[str, QLabel] = {}
        self.previous_buttons: dict[str, QPushButton] = {}
        self.next_buttons: dict[str, QPushButton] = {}

        root = QVBoxLayout(self)
        title = QLabel("Nya möjligheter")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        explanation = QLabel(
            "Annonsklassificeringen följer sparade kriteriebevis. Tomma eller manuellt importerade "
            "uppgifter visas som ogranskade tills källan faktiskt bekräftar dem."
        )
        explanation.setObjectName("Muted")
        explanation.setWordWrap(True)
        root.addWidget(explanation)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("opportunityTabs")
        for label, classification, description in self._BUCKETS:
            self.tabs.addTab(self._listing_bucket(classification, description), label)
        self.tabs.addTab(self._off_market_bucket(), "Off-market-tips")
        self.tabs.currentChanged.connect(self._tab_changed)
        root.addWidget(self.tabs, 1)

    def _listing_bucket(self, classification: str, description: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(description)
        note.setObjectName("Muted")
        layout.addWidget(note)
        query = ListingQuery(match_classification=classification)
        model = ListingTableModel(self.listings, query=query, parent=page)
        table = QTableView()
        table.setModel(model)
        table.setSortingEnabled(True)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        table.doubleClicked.connect(
            lambda index, key=classification: self._open_listing(key, index.row())
        )
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setMinimumSectionSize(92)
        table.setColumnWidth(0, 165)
        table.setColumnWidth(1, 140)
        table.setColumnWidth(2, 220)
        layout.addWidget(table, 1)

        controls = QHBoxLayout()
        previous = QPushButton("← Föregående")
        next_page = QPushButton("Nästa →")
        label = QLabel("Hämtar annonser…")
        label.setObjectName("Muted")
        previous.clicked.connect(lambda _checked=False, m=model: m.set_page(m.query.page - 1))
        next_page.clicked.connect(lambda _checked=False, m=model: m.set_page(m.query.page + 1))
        model.rows_loaded.connect(
            lambda page_number, total, shown, key=classification: self._update_bucket(
                key, page_number, total, shown
            )
        )
        model.load_failed.connect(
            lambda _page_number, message, target=label: target.setText(message)
        )
        controls.addWidget(previous)
        controls.addWidget(next_page)
        controls.addStretch(1)
        controls.addWidget(label)
        layout.addLayout(controls)

        self.models[classification] = model
        self.tables[classification] = table
        self.page_labels[classification] = label
        self.previous_buttons[classification] = previous
        self.next_buttons[classification] = next_page
        model.reload()
        return page

    def _update_bucket(self, key: str, page: int, total: int, shown: int) -> None:
        model = self.models[key]
        self.page_labels[key].setText(
            f"{total:,} annonser · {shown} på sidan · sida {page + 1}".replace(",", " ")
        )
        self.previous_buttons[key].setEnabled(page > 0 and not model.is_loading)
        self.next_buttons[key].setEnabled(
            (page + 1) * model.query.page_size < total and not model.is_loading
        )

    def _open_listing(self, key: str, row: int) -> None:
        model = self.models[key]
        record = model.record_at(row)
        detail = self.listings.fetch_detail(record.id) if record is not None else None
        if detail is not None:
            ListingDetailsDialog(detail, review=None, parent=self).exec()

    def _off_market_bucket(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(
            "Personliga tips visas separat från offentliga annonser och är alltid ogranskade "
            "tills du själv har verifierat dem."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.off_market_table = QTableWidget(0, 6)
        self.off_market_table.setObjectName("offMarketOpportunitiesTable")
        self.off_market_table.setHorizontalHeaderLabels(
            ("Plats", "Tillgänglighet", "Hyra (uppskattad)", "Rum", "Avtal", "Status")
        )
        self.off_market_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.off_market_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.off_market_table, 1)
        self.off_market_count = QLabel()
        self.off_market_count.setObjectName("Muted")
        layout.addWidget(self.off_market_count)
        self._refresh_off_market()
        return page

    def _refresh_off_market(self) -> None:
        rows = self.network.opportunities()
        self.off_market_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = (
                row.location or "Okänd",
                row.expected_availability.isoformat() if row.expected_availability else "Okänd",
                f"{row.estimated_rent_sek} kr" if row.estimated_rent_sek else "Okänd",
                str(row.rooms) if row.rooms is not None else "Okänt",
                row.contract_type or "Okänt",
                row.verification_status,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, row.id)
                self.off_market_table.setItem(index, column, item)
        self.off_market_table.resizeColumnsToContents()
        self.off_market_count.setText(
            f"{len(rows)} off-market-tips · visas utanför annonsmatchningen"
        )

    def _tab_changed(self, index: int) -> None:
        if index == len(self._BUCKETS):
            self._refresh_off_market()
