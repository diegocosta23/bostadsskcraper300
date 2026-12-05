"""Draft and review applications with exact recipient/content approval."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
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

from housing_hunter.applications.repository import ApplicationRepository


class ApplicationsPage(QWidget):
    def __init__(self, repository: ApplicationRepository, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.repository = repository
        root = QVBoxLayout(self)
        title = QLabel("Ansökningar")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        note = QLabel(
            "Utkast skickas inte. Godkännande binds till exakt mottagare och exakt meddelandetext."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        root.addWidget(note)
        splitter = QSplitter(Qt.Orientation.Vertical)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(("Status", "Annons", "Mottagare", "Godkänd"))
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._load_selected)
        splitter.addWidget(self.table)
        editor = QWidget()
        layout = QVBoxLayout(editor)
        form = QFormLayout()
        self.listing_choice = QComboBox()
        for listing_id, label in repository.available_listings():
            self.listing_choice.addItem(label, listing_id)
        form.addRow("Annons för nytt utkast", self.listing_choice)
        self.recipient = QLineEdit()
        self.recipient.setPlaceholderText("Mottagaradress från annonsen")
        form.addRow("Mottagare", self.recipient)
        layout.addLayout(form)
        self.message = QPlainTextEdit()
        self.message.setPlaceholderText("Svenskt ansökningsutkast")
        layout.addWidget(self.message, 1)
        actions = QHBoxLayout()
        self.create_button = QPushButton("Skapa utkast för vald annons")
        self.create_button.clicked.connect(self._create)
        actions.addWidget(self.create_button)
        self.save_button = QPushButton("Spara ändringar")
        self.save_button.setObjectName("SecondaryButton")
        self.save_button.clicked.connect(self._save)
        actions.addWidget(self.save_button)
        self.approve_button = QPushButton("Godkänn exakt mottagare och text")
        self.approve_button.clicked.connect(self._approve)
        actions.addWidget(self.approve_button)
        self.delete_button = QPushButton("Radera utkast")
        self.delete_button.setObjectName("SecondaryButton")
        self.delete_button.clicked.connect(self._delete)
        actions.addWidget(self.delete_button)
        layout.addLayout(actions)
        splitter.addWidget(editor)
        splitter.setSizes([220, 520])
        root.addWidget(splitter, 1)
        self.refresh()

    def refresh(self, select_application: str | None = None) -> None:
        rows = self.repository.list_recent()
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = (
                row.status.value,
                row.listing_id,
                row.recipient or "",
                "Ja" if row.approved_at else "Nej",
            )
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if col == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, row.id)
                self.table.setItem(index, col, cell)
            if row.id == select_application:
                self.table.selectRow(index)
        self.table.resizeColumnsToContents()

    def _selected_id(self) -> str | None:
        row = self.table.currentRow()
        cell = self.table.item(row, 0) if row >= 0 else None
        return str(cell.data(Qt.ItemDataRole.UserRole)) if cell else None

    def _load_selected(self) -> None:
        identity = self._selected_id()
        row = next((item for item in self.repository.list_recent() if item.id == identity), None)
        if row:
            self.message.setPlainText(row.draft_text)
            self.recipient.setText(row.recipient or "")

    def _create(self) -> None:
        listing_id = self.listing_choice.currentData()
        if not listing_id:
            QMessageBox.information(self, "Inga annonser", "Skapa eller importera en annons först.")
            return
        try:
            self.repository.create_draft(str(listing_id))
        except ValueError as exc:
            QMessageBox.warning(self, "Utkastet kunde inte skapas", str(exc))
        self.refresh()

    def _save(self) -> None:
        identity = self._selected_id()
        if not identity:
            return
        try:
            self.repository.update_draft(
                identity, recipient=self.recipient.text(), message=self.message.toPlainText()
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Utkastet kunde inte sparas", str(exc))
        self.refresh()

    def _approve(self) -> None:
        identity = self._selected_id()
        recipient = self.recipient.text()
        message = self.message.toPlainText()
        if not identity:
            return
        result = QMessageBox.question(
            self,
            "Godkänn innehåll",
            f"Godkänner du exakt detta innehåll för {recipient}?\n\n{message}\n\n"
            "Detta skickar ingenting.",
        )
        try:
            self.repository.approve_exact_content(
                identity,
                recipient=recipient,
                message=message,
                explicitly_confirmed=result == QMessageBox.StandardButton.Yes,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Godkännande kunde inte registreras", str(exc))
        self.refresh()

    def _delete(self) -> None:
        identity = self._selected_id()
        if (
            identity
            and QMessageBox.question(self, "Radera utkast", "Radera utkast och krypterad profil?")
            == QMessageBox.StandardButton.Yes
        ):
            self.repository.delete(identity)
            self.message.clear()
            self.recipient.clear()
            self.refresh()
