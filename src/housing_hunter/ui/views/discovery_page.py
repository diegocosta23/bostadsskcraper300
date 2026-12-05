"""Manual-only source discovery inbox for URL and pasted text submissions."""

from __future__ import annotations

from urllib.parse import urlencode

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.discovery.repository import (
    CLASSIFICATIONS,
    SOURCE_CATEGORIES,
    DiscoveryRepository,
)

CATEGORY_LABELS = {
    "private_landlord": "Privat hyresvärd",
    "housing_association": "Bostadsförening",
    "marketplace": "Marknadsplats",
    "rental_platform": "Uthyrningsplattform",
    "direct_portal": "Direktportal",
    "search_discovery": "Söktjänst",
    "small_property_company": "Mindre fastighetsbolag",
    "other": "Övrigt",
}
CLASSIFICATION_LABELS = {
    "landlord": "Hyresvärd",
    "housing_association": "Bostadsförening",
    "platform": "Plattform",
    "other": "Övrigt",
}
SEARCH_PRESETS = (
    ("Fastighetsägare med lediga bostäder i Solna", "fastighetsägare Solna lediga lägenheter"),
    (
        "Förstahandskontrakt utan kö i Sundbyberg",
        "förstahandskontrakt Sundbyberg utan kö",
    ),
    ("Direktuthyrning i Sundbyberg", "direktuthyrning Sundbyberg hyresrätt"),
)


def build_manual_search_url(query: str) -> str:
    """Build a user-triggered browser search URL without making an app HTTP request."""
    normalized = query.strip()
    if not normalized:
        raise ValueError("Ange sökord först.")
    return f"https://www.google.com/search?{urlencode({'q': normalized})}"


class DiscoveryPage(QWidget):
    """Store and review candidates supplied by the user; never fetches submitted URLs."""

    def __init__(self, repository: DiscoveryRepository, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.repository = repository
        self._build_ui()
        self._load_candidates()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        heading = QLabel("Upptäcktsmotor")
        heading.setObjectName("PageTitle")
        root.addWidget(heading)
        info = QLabel(
            "Sökningen öppnas bara i din webbläsare när du klickar. Appen läser inte resultaten. "
            "Välj en sida där och klistra sedan in dess URL eller text nedan; appen hämtar aldrig "
            "den inklistrade URL:en."
        )
        info.setObjectName("Muted")
        info.setWordWrap(True)
        root.addWidget(info)

        search_row = QHBoxLayout()
        self.search_preset = QComboBox()
        self.search_preset.setObjectName("discoverySearchPreset")
        self.search_preset.addItem("Välj svensk sökning…", "")
        for label, query in SEARCH_PRESETS:
            self.search_preset.addItem(label, query)
        self.search_query_input = QLineEdit()
        self.search_query_input.setObjectName("discoverySearchQuery")
        self.search_query_input.setAccessibleName("Sökord för webbläsaren")
        self.search_query_input.setPlaceholderText("Sökord som öppnas i webbläsaren")
        self.open_search_button = QPushButton("Öppna webbsökning")
        self.open_search_button.clicked.connect(self._open_manual_search)
        self.search_preset.currentIndexChanged.connect(self._select_search_preset)
        search_row.addWidget(self.search_preset)
        search_row.addWidget(self.search_query_input, 1)
        search_row.addWidget(self.open_search_button)
        root.addLayout(search_row)
        self.search_status = QLabel(
            "Webbsökningen är manuell; resultat importeras inte automatiskt."
        )
        self.search_status.setObjectName("Muted")
        root.addWidget(self.search_status)

        splitter = QSplitter(Qt.Orientation.Vertical)
        form_widget = QWidget()
        form = QFormLayout(form_widget)
        form.setContentsMargins(16, 12, 16, 12)
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Namn på källa eller tips (valfritt)")
        self.title_input.setAccessibleName("Källnamn")
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://… (valfritt om du klistrar in text)")
        self.url_input.setAccessibleName("Ursprunglig URL")
        self.category_input = QComboBox()
        self.category_input.addItem("Välj källkategori", None)
        for category in SOURCE_CATEGORIES:
            self.category_input.addItem(CATEGORY_LABELS[category], category)
        self.classification_input = QComboBox()
        self.classification_input.addItem("Välj klassificering", None)
        for classification in CLASSIFICATIONS:
            self.classification_input.addItem(CLASSIFICATION_LABELS[classification], classification)
        self.confidence_enabled = QCheckBox("Ange manuell tilltro")
        self.confidence_input = QDoubleSpinBox()
        self.confidence_input.setRange(0.0, 1.0)
        self.confidence_input.setSingleStep(0.05)
        self.confidence_input.setDecimals(2)
        self.confidence_input.setValue(0.5)
        self.confidence_input.setEnabled(False)
        self.confidence_enabled.toggled.connect(self.confidence_input.setEnabled)
        confidence_row = QHBoxLayout()
        confidence_row.addWidget(self.confidence_enabled)
        confidence_row.addWidget(self.confidence_input)
        confidence_row.addStretch(1)
        self.text_input = QPlainTextEdit()
        self.text_input.setPlaceholderText("Klistra in den text du vill granska, max 64 000 tecken")
        self.text_input.setAccessibleName("Inklistrad källtext")
        self.text_input.setMaximumBlockCount(5_000)
        self.save_button = QPushButton("Spara som ogranskad kandidat")
        self.save_button.clicked.connect(self._save_candidate)
        form.addRow("Namn", self.title_input)
        form.addRow("Ursprunglig URL", self.url_input)
        form.addRow("Källkategori", self.category_input)
        form.addRow("Klassificering", self.classification_input)
        form.addRow("Tilltro", confidence_row)
        form.addRow("Inklistrad text", self.text_input)
        form.addRow("", self.save_button)
        splitter.addWidget(form_widget)

        review_widget = QWidget()
        review_layout = QVBoxLayout(review_widget)
        review_layout.setContentsMargins(0, 8, 0, 0)
        self.candidate_table = QTableWidget(0, 6)
        self.candidate_table.setHorizontalHeaderLabels(
            ("Namn", "Kategori", "Typ", "Tilltro", "Status", "Ursprunglig URL")
        )
        self.candidate_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.candidate_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.candidate_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.candidate_table.setAlternatingRowColors(True)
        self.candidate_table.itemSelectionChanged.connect(self._show_selected)
        review_layout.addWidget(self.candidate_table, 1)
        detail_row = QHBoxLayout()
        self.candidate_text = QPlainTextEdit()
        self.candidate_text.setReadOnly(True)
        self.candidate_text.setPlaceholderText("Välj en kandidat för att läsa inklistrad text")
        self.candidate_text.setMaximumHeight(110)
        self.delete_button = QPushButton("Ta bort markerad kandidat")
        self.delete_button.setObjectName("SecondaryButton")
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self._delete_selected)
        self.import_button = QPushButton("Tolka inklistrad text som ogranskad annons")
        self.import_button.setObjectName("SecondaryButton")
        self.import_button.setEnabled(False)
        self.import_button.clicked.connect(self._import_selected)
        detail_row.addWidget(self.candidate_text, 1)
        detail_row.addWidget(self.import_button)
        detail_row.addWidget(self.delete_button)
        review_layout.addLayout(detail_row)
        splitter.addWidget(review_widget)
        splitter.setSizes([320, 420])
        root.addWidget(splitter, 1)

    def _select_search_preset(self, index: int) -> None:
        query = self.search_preset.itemData(index)
        if query:
            self.search_query_input.setText(str(query))

    def _open_manual_search(self) -> None:
        try:
            url = build_manual_search_url(self.search_query_input.text())
        except ValueError as exc:
            QMessageBox.information(self, "Sökord saknas", str(exc))
            return
        if QDesktopServices.openUrl(QUrl(url)):
            self.search_status.setText(
                "Sökningen öppnades i webbläsaren. Granska resultatet där och lägg till "
                "en källa manuellt."
            )
        else:
            QMessageBox.warning(
                self, "Webbläsaren kunde inte öppnas", "Öppna sökningen manuellt i din webbläsare."
            )

    def _save_candidate(self) -> None:
        category = self.category_input.currentData()
        classification = self.classification_input.currentData()
        if category is None or classification is None:
            QMessageBox.warning(self, "Kandidaten kunde inte sparas", "Välj kategori och typ.")
            return
        try:
            self.repository.capture(
                title=self.title_input.text(),
                category=str(category),
                classification=str(classification),
                original_url=self.url_input.text(),
                pasted_text=self.text_input.toPlainText(),
                confidence=(
                    self.confidence_input.value() if self.confidence_enabled.isChecked() else None
                ),
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Kandidaten kunde inte sparas", str(exc))
            return
        self.title_input.clear()
        self.url_input.clear()
        self.text_input.clear()
        self.confidence_enabled.setChecked(False)
        self._load_candidates()

    def _load_candidates(self) -> None:
        candidates = self.repository.list_recent()
        self.candidate_table.setRowCount(len(candidates))
        for row, candidate in enumerate(candidates):
            title = candidate.title or "Namnlöst tips"
            values = (
                title,
                CATEGORY_LABELS.get(candidate.category, candidate.category),
                CLASSIFICATION_LABELS.get(candidate.classification, candidate.classification),
                f"{candidate.confidence:.0%}" if candidate.confidence is not None else "Ej angiven",
                "Ogranskad" if candidate.status == "pending_review" else candidate.status,
                candidate.original_url or "Endast inklistrad text",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, candidate.id)
                self.candidate_table.setItem(row, column, item)
        self.candidate_table.resizeColumnsToContents()
        self.candidate_text.clear()
        self.delete_button.setEnabled(False)
        self.import_button.setEnabled(False)

    def _selected_id(self) -> str | None:
        row = self.candidate_table.currentRow()
        if row < 0:
            return None
        item = self.candidate_table.item(row, 0)
        return str(item.data(Qt.ItemDataRole.UserRole)) if item is not None else None

    def _show_selected(self) -> None:
        candidate_id = self._selected_id()
        self.delete_button.setEnabled(candidate_id is not None)
        if candidate_id is None:
            self.candidate_text.clear()
            return
        candidate = next(
            (item for item in self.repository.list_recent() if item.id == candidate_id), None
        )
        self.candidate_text.setPlainText(candidate.pasted_text or "") if candidate else None
        self.import_button.setEnabled(
            bool(candidate and candidate.pasted_text and candidate.status == "pending_review")
        )

    def _import_selected(self) -> None:
        candidate_id = self._selected_id()
        if candidate_id is None:
            return
        result = QMessageBox.question(
            self,
            "Skapa ogranskad annons",
            "Tolka enbart den inklistrade texten lokalt och skapa en ogranskad annons? "
            "Ingen URL öppnas. Alla saknade eller oklara fakta förblir okända.",
        )
        if result != QMessageBox.StandardButton.Yes:
            return
        try:
            self.repository.import_as_listing(candidate_id)
        except ValueError as exc:
            QMessageBox.warning(self, "Annonsen kunde inte skapas", str(exc))
            return
        self._load_candidates()

    def _delete_selected(self) -> None:
        candidate_id = self._selected_id()
        if candidate_id is None:
            return
        result = QMessageBox.question(
            self,
            "Ta bort kandidat",
            "Ta bort kandidatens inklistrade text och metadata från den lokala databasen?",
        )
        if result == QMessageBox.StandardButton.Yes:
            self.repository.delete(candidate_id)
            self._load_candidates()
