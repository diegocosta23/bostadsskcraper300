"""Local contacts, referrals, and off-market opportunity workspace."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.network.repository import NetworkRepository
from housing_hunter.network.templates import landlord_intro


class NetworkPage(QWidget):
    """Editable local relationship registers with draft-only message generation."""

    def __init__(self, repository: NetworkRepository, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.repository = repository
        root = QVBoxLayout(self)
        title = QLabel("Nätverk och tips")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        note = QLabel(
            "Kontaktuppgifter sparas lokalt. Meddelanden skapas som redigerbara utkast "
            "och skickas aldrig här."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        root.addWidget(note)
        self.tabs = QTabWidget()
        self.contact_table = self._table(
            ("Namn", "Organisation", "Typ", "E-post", "Telefon", "Uppföljning")
        )
        self.referral_table = self._table(
            ("Status", "Mottaget", "Kontakt", "Annons", "Möjlighet", "Anteckning")
        )
        self.opportunity_table = self._table(
            ("Plats", "Tillgänglig", "Hyra", "Rum", "Avtal", "Verifiering")
        )
        self.tabs.addTab(
            self._tab(
                self.contact_table,
                self._add_contact,
                self._delete_contact,
                self._draft_message,
                self._edit_contact,
            ),
            "Kontakter",
        )
        self.tabs.addTab(
            self._tab(
                self.referral_table,
                self._add_referral,
                self._delete_referral,
                edit=self._edit_referral,
            ),
            "Hänvisningar",
        )
        self.tabs.addTab(
            self._tab(
                self.opportunity_table,
                self._add_opportunity,
                self._delete_opportunity,
                edit=self._edit_opportunity,
            ),
            "Off-market",
        )
        root.addWidget(self.tabs, 1)
        self.refresh()

    @staticmethod
    def _table(headers: tuple[str, ...]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        return table

    def _tab(
        self,
        table: QTableWidget,
        add: object,
        delete: object,
        extra: object | None = None,
        edit: object | None = None,
    ) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(table, 1)
        add_button = QPushButton("Lägg till")
        add_button.clicked.connect(add)
        delete_button = QPushButton("Ta bort markerad")
        delete_button.setObjectName("SecondaryButton")
        delete_button.clicked.connect(delete)
        layout.addWidget(add_button)
        if extra is not None:
            draft_button = QPushButton("Skapa meddelandeutkast")
            draft_button.setObjectName("SecondaryButton")
            draft_button.clicked.connect(extra)
            layout.addWidget(draft_button)
        if edit is not None:
            edit_button = QPushButton("Redigera markerad")
            edit_button.setObjectName("SecondaryButton")
            edit_button.clicked.connect(edit)
            layout.addWidget(edit_button)
        layout.addWidget(delete_button)
        return page

    def refresh(self) -> None:
        contacts = self.repository.contacts()
        self.contact_table.setRowCount(len(contacts))
        for row_idx, contact in enumerate(contacts):
            values = (
                contact.name,
                contact.organization or "",
                contact.relationship_category,
                contact.business_email or "",
                contact.business_phone or "",
                contact.follow_up_at.strftime("%Y-%m-%d") if contact.follow_up_at else "",
            )
            self._set_row(self.contact_table, row_idx, values, contact.id)
        referrals = self.repository.referrals()
        self.referral_table.setRowCount(len(referrals))
        for row_idx, referral in enumerate(referrals):
            values = (
                referral.status,
                referral.tip_received_at.strftime("%Y-%m-%d"),
                referral.contact_id or "",
                referral.listing_id or "",
                referral.off_market_opportunity_id or "",
                referral.notes or "",
            )
            self._set_row(self.referral_table, row_idx, values, referral.id)
        opportunities = self.repository.opportunities()
        self.opportunity_table.setRowCount(len(opportunities))
        for row_idx, item in enumerate(opportunities):
            values = (
                item.location or "",
                item.expected_availability.isoformat() if item.expected_availability else "",
                str(item.estimated_rent_sek or ""),
                str(item.rooms or ""),
                item.contract_type or "",
                item.verification_status,
            )
            self._set_row(self.opportunity_table, row_idx, values, item.id)
        for table in (self.contact_table, self.referral_table, self.opportunity_table):
            table.resizeColumnsToContents()

    @staticmethod
    def _set_row(table: QTableWidget, row: int, values: tuple[str, ...], identity: str) -> None:
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            if col == 0:
                item.setData(Qt.ItemDataRole.UserRole, identity)
            table.setItem(row, col, item)

    @staticmethod
    def _selected_id(table: QTableWidget) -> str | None:
        row = table.currentRow()
        item = table.item(row, 0) if row >= 0 else None
        return str(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _add_contact(self) -> None:
        name, ok = QInputDialog.getText(self, "Ny kontakt", "Namn:")
        if not ok or not name.strip():
            return
        org, _ = QInputDialog.getText(self, "Ny kontakt", "Organisation (valfritt):")
        email, _ = QInputDialog.getText(self, "Ny kontakt", "E-post (valfritt):")
        phone, _ = QInputDialog.getText(self, "Ny kontakt", "Telefon (valfritt):")
        follow_text, _ = QInputDialog.getText(
            self, "Ny kontakt", "Uppföljningsdatum YYYY-MM-DD (valfritt):"
        )
        try:
            follow_up = (
                datetime.combine(date.fromisoformat(follow_text), time(9), UTC)
                if follow_text.strip()
                else None
            )
        except ValueError:
            QMessageBox.warning(self, "Ogiltigt datum", "Använd formatet YYYY-MM-DD.")
            return
        try:
            self.repository.create_contact(
                name=name, organization=org, email=email, phone=phone, follow_up_at=follow_up
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Kontakten kunde inte sparas", str(exc))
        self.refresh()

    def _add_referral(self) -> None:
        contacts = self.repository.contacts()
        choices = ["Allmänt tips"] + [f"{item.name} — {item.id}" for item in contacts]
        selected, ok = QInputDialog.getItem(self, "Ny hänvisning", "Kontakt:", choices, 0, False)
        if ok:
            contact_id = selected.rsplit(" — ", 1)[-1] if " — " in selected else None
            self.repository.create_referral(contact_id=contact_id)
            self.refresh()

    def _add_opportunity(self) -> None:
        location, ok = QInputDialog.getText(self, "Ny off-market-möjlighet", "Plats:")
        if not ok:
            return
        notes, _ = QInputDialog.getText(self, "Ny off-market-möjlighet", "Källa/evidensnotering:")
        self.repository.create_opportunity(location=location, evidence_notes=notes)
        self.refresh()

    def _edit_contact(self) -> None:
        identity = self._selected_id(self.contact_table)
        row = next((item for item in self.repository.contacts() if item.id == identity), None)
        if row is None:
            return
        name, ok = QInputDialog.getText(self, "Redigera kontakt", "Namn:", text=row.name)
        if not ok:
            return
        org, _ = QInputDialog.getText(
            self, "Redigera kontakt", "Organisation:", text=row.organization or ""
        )
        email, _ = QInputDialog.getText(
            self, "Redigera kontakt", "E-post:", text=row.business_email or ""
        )
        phone, _ = QInputDialog.getText(
            self, "Redigera kontakt", "Telefon:", text=row.business_phone or ""
        )
        notes, _ = QInputDialog.getMultiLineText(
            self, "Redigera kontakt", "Anteckningar:", row.notes or ""
        )
        follow_text, _ = QInputDialog.getText(
            self,
            "Redigera kontakt",
            "Uppföljningsdatum YYYY-MM-DD:",
            text=row.follow_up_at.date().isoformat() if row.follow_up_at else "",
        )
        try:
            follow_up = (
                datetime.combine(date.fromisoformat(follow_text), time(9), UTC)
                if follow_text.strip()
                else None
            )
        except ValueError:
            QMessageBox.warning(self, "Ogiltigt datum", "Använd formatet YYYY-MM-DD.")
            return
        self.repository.update_contact(
            row.id,
            name=name,
            organization=org,
            business_email=email,
            business_phone=phone,
            notes=notes,
            follow_up_at=follow_up,
        )
        self.refresh()

    def _edit_referral(self) -> None:
        identity = self._selected_id(self.referral_table)
        row = next((item for item in self.repository.referrals() if item.id == identity), None)
        if row is None:
            return
        statuses = {
            "Ny": "new",
            "Kontaktad": "contacted",
            "Följ upp": "follow_up",
            "Avslutad": "closed",
        }
        label, ok = QInputDialog.getItem(
            self, "Uppdatera hänvisning", "Status:", list(statuses), 0, False
        )
        if ok:
            notes, _ = QInputDialog.getMultiLineText(
                self, "Uppdatera hänvisning", "Anteckning:", row.notes or ""
            )
            self.repository.update_referral(row.id, status=statuses[label], notes=notes)
            self.refresh()

    def _edit_opportunity(self) -> None:
        identity = self._selected_id(self.opportunity_table)
        row = next((item for item in self.repository.opportunities() if item.id == identity), None)
        if row is None:
            return
        location, ok = QInputDialog.getText(
            self, "Redigera möjlighet", "Plats:", text=row.location or ""
        )
        if not ok:
            return
        notes, _ = QInputDialog.getMultiLineText(
            self, "Redigera möjlighet", "Källa/evidensnotering:", row.evidence_notes or ""
        )
        self.repository.update_opportunity(row.id, location=location, evidence_notes=notes)
        self.refresh()

    @staticmethod
    def _confirm_delete(parent: QWidget, title: str, message: str) -> bool:
        return QMessageBox.question(parent, title, message) == QMessageBox.StandardButton.Yes

    def _delete_contact(self) -> None:
        identity = self._selected_id(self.contact_table)
        if identity and self._confirm_delete(
            self, "Radera kontakt", "Ta bort kontakten och dess hänvisningsanteckningar permanent?"
        ):
            self.repository.delete_contact(identity)
            self.refresh()

    def _delete_referral(self) -> None:
        identity = self._selected_id(self.referral_table)
        if identity and self._confirm_delete(
            self, "Ta bort hänvisning", "Ta bort hänvisningen och uppföljningshistoriken?"
        ):
            self.repository.delete_referral(identity)
            self.refresh()

    def _delete_opportunity(self) -> None:
        identity = self._selected_id(self.opportunity_table)
        if identity and self._confirm_delete(
            self, "Ta bort möjlighet", "Ta bort den markerade off-market-möjligheten?"
        ):
            self.repository.delete_opportunity(identity)
            self.refresh()

    def _draft_message(self) -> None:
        identity = self._selected_id(self.contact_table)
        contact = next((row for row in self.repository.contacts() if row.id == identity), None)
        if not contact:
            return
        draft = landlord_intro(
            name=contact.name,
            area="Solna eller Sundbyberg",
            rooms="1–2",
            move_in="flexibelt",
            introduction="",
        )
        QMessageBox.information(self, "Meddelandeutkast — skickas inte", draft)
