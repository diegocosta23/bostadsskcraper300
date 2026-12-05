"""Searchable local register for landlord organizations and source evidence."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.landlords.repository import LandlordRecord, LandlordRepository


class _LandlordDialog(QDialog):
    def __init__(self, parent: QWidget, record: LandlordRecord | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Redigera hyresvärd" if record else "Lägg till hyresvärd")
        self.setMinimumWidth(520)
        form = QFormLayout(self)
        self.name_input = QLineEdit(record.name if record else "")
        self.name_input.setObjectName("landlordName")
        self.name_input.setAccessibleName("Hyresvärdens namn")
        form.addRow("Namn *", self.name_input)
        self.org_number_input = QLineEdit(record.organization_number if record else "")
        form.addRow("Organisationsnummer", self.org_number_input)
        self.website_input = QLineEdit(record.website if record else "")
        self.website_input.setPlaceholderText("https://…")
        form.addRow("Webbplats", self.website_input)
        self.email_input = QLineEdit(record.business_email if record else "")
        form.addRow("Företagets e-post", self.email_input)
        self.phone_input = QLineEdit(record.business_phone if record else "")
        form.addRow("Företagets telefon", self.phone_input)
        self.source_input = QLineEdit(record.contact_source_url if record else "")
        self.source_input.setPlaceholderText("Var kontaktuppgifterna verifierades")
        form.addRow("Källadress för kontaktuppgifter", self.source_input)
        self.notes_input = QPlainTextEdit(record.notes if record else "")
        self.notes_input.setMaximumHeight(110)
        form.addRow("Anteckningar", self.notes_input)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def values(self) -> dict[str, str]:
        return {
            "name": self.name_input.text(),
            "organization_number": self.org_number_input.text(),
            "website": self.website_input.text(),
            "business_email": self.email_input.text(),
            "business_phone": self.phone_input.text(),
            "contact_source_url": self.source_input.text(),
            "notes": self.notes_input.toPlainText(),
        }


class LandlordsPage(QWidget):
    """Editable business directory; adding records never triggers a network request."""

    HEADERS = (
        "Hyresvärd",
        "Org.nr",
        "Företags-e-post",
        "Telefon",
        "Webbplats",
        "Kontaktkälla",
        "Annonser",
    )

    def __init__(self, repository: LandlordRepository, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.repository = repository
        layout = QVBoxLayout(self)
        title = QLabel("Hyresvärdar")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        explanation = QLabel(
            "Lokalt register. Lägg bara in uppgifter du själv har verifierat och ange deras källa. "
            "Webbplatser hämtas inte automatiskt."
        )
        explanation.setObjectName("Muted")
        explanation.setWordWrap(True)
        layout.addWidget(explanation)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("landlordSearch")
        self.search_input.setPlaceholderText("Sök namn, organisationsnummer eller kontaktuppgift…")
        self.search_input.setAccessibleName("Sök hyresvärdar")
        layout.addWidget(self.search_input)

        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setObjectName("landlordsTable")
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        self.add_button = QPushButton("Lägg till hyresvärd")
        self.edit_button = QPushButton("Redigera")
        self.delete_button = QPushButton("Ta bort")
        self.delete_button.setObjectName("SecondaryButton")
        self.open_button = QPushButton("Öppna webbplats")
        self.open_button.setObjectName("SecondaryButton")
        for button in (self.add_button, self.edit_button, self.delete_button, self.open_button):
            actions.addWidget(button)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.search_input.textChanged.connect(self.refresh)
        self.add_button.clicked.connect(self._add)
        self.edit_button.clicked.connect(self._edit)
        self.delete_button.clicked.connect(self._delete)
        self.open_button.clicked.connect(self._open_website)
        self.table.itemDoubleClicked.connect(lambda _item: self._edit())
        self.refresh()

    def refresh(self) -> None:
        rows = self.repository.landlords(self.search_input.text())
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = (
                row.name,
                row.organization_number or "",
                row.business_email or "",
                row.business_phone or "",
                row.website or "",
                row.contact_source_url or "",
                str(row.listing_count),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row.id)
                self.table.setItem(index, column, item)
        self.table.setSortingEnabled(True)
        self.table.resizeColumnsToContents()

    def _selected(self) -> LandlordRecord | None:
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 else None
        identity = str(item.data(Qt.ItemDataRole.UserRole)) if item else None
        return self.repository.get(identity) if identity else None

    def _add(self) -> None:
        dialog = _LandlordDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.repository.create(**dialog.values())
            except ValueError as exc:
                QMessageBox.warning(self, "Hyresvärden kunde inte sparas", str(exc))
            self.refresh()

    def _edit(self) -> None:
        record = self._selected()
        if record is None:
            return
        dialog = _LandlordDialog(self, record)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                self.repository.update(record.id, **dialog.values())
            except ValueError as exc:
                QMessageBox.warning(self, "Hyresvärden kunde inte sparas", str(exc))
            self.refresh()

    def _delete(self) -> None:
        record = self._selected()
        if record is None:
            return
        linked = (
            f" {record.listing_count} annons(er) behålls och kopplas loss."
            if record.listing_count
            else ""
        )
        answer = QMessageBox.question(
            self,
            "Ta bort hyresvärd",
            f"Ta bort {record.name}?{linked}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.repository.delete(record.id)
            self.refresh()

    def _open_website(self) -> None:
        record = self._selected()
        if record and record.website:
            QDesktopServices.openUrl(QUrl(record.website))
