"""Actual scan history, event log, and local notification inbox."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.scans.repository import MonitoringRepository
from housing_hunter.scans.scheduler import ScanScheduler

NOTIFICATION_LABELS = {
    "new_apartment": "Ny verifierad bostad",
    "new_landlord": "Ny hyresvärd",
    "possible_off_market": "Nytt off-market-tips",
    "relevant_referral": "Ny hänvisning",
    "application_follow_up": "Ansökan att följa upp",
    "availability_changed": "Tillgänglighet ändrad",
    "failed_scan": "Bevakningskörning misslyckades",
    "source_adapter_unavailable": "Källa saknar adapter",
}


class MonitoringPage(QWidget):
    def __init__(
        self,
        repository: MonitoringRepository,
        scheduler: ScanScheduler,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.repository = repository
        self.scheduler = scheduler
        root = QVBoxLayout(self)
        title = QLabel("Händelselogg och bevakning")
        title.setObjectName("PageTitle")
        root.addWidget(title)
        note = QLabel(
            "Körningar visar verkliga utfall. Källor utan adapter markeras som ej tillgängliga "
            "och ger inga låtsasträffar."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        root.addWidget(note)
        self.run_button = QPushButton("Kör bevakning nu")
        self.run_button.clicked.connect(self._run_now)
        root.addWidget(self.run_button)
        self.tabs = QTabWidget()
        self.scans_table = self._table(("Start", "Utlösare", "Status", "Källor", "Fel"))
        self.events_table = self._table(("Tid", "Nivå", "Händelse", "Meddelande"))
        self.notifications_table = self._table(("Tid", "Typ", "Objekt", "ID", "Läst"))
        self.tabs.addTab(self.scans_table, "Körningar")
        self.tabs.addTab(self.events_table, "Händelser")
        notification_tab = QWidget()
        notification_layout = QVBoxLayout(notification_tab)
        notification_layout.addWidget(self.notifications_table, 1)
        self.ack_button = QPushButton("Markera som läst")
        self.ack_button.clicked.connect(self._acknowledge)
        notification_layout.addWidget(self.ack_button)
        self.tabs.addTab(notification_tab, "Notiser")
        root.addWidget(self.tabs, 1)
        self.refresh()

    @staticmethod
    def _table(headers: tuple[str, ...]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        return table

    @staticmethod
    def _fill(
        table: QTableWidget, rows: list[tuple[str, ...]], ids: list[str] | None = None
    ) -> None:
        table.setRowCount(len(rows))
        for r, values in enumerate(rows):
            for c, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if c == 0 and ids:
                    cell.setData(Qt.ItemDataRole.UserRole, ids[r])
                table.setItem(r, c, cell)
        table.resizeColumnsToContents()

    def refresh(self) -> None:
        scans = self.repository.scans()
        self._fill(
            self.scans_table,
            [
                (
                    row.started_at.strftime("%Y-%m-%d %H:%M:%S"),
                    row.trigger,
                    row.status,
                    str(row.sources_checked),
                    str(row.failures),
                )
                for row in scans
            ],
        )
        events = self.repository.events()
        self._fill(
            self.events_table,
            [
                (
                    row.occurred_at.strftime("%Y-%m-%d %H:%M:%S"),
                    row.level,
                    row.event_type,
                    row.message,
                )
                for row in events
            ],
        )
        notifications = self.repository.notifications()
        self._fill(
            self.notifications_table,
            [
                (
                    row.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                    NOTIFICATION_LABELS.get(row.notification_type, row.notification_type),
                    row.object_type,
                    row.object_id,
                    "Ja" if row.is_read else "Nej",
                )
                for row in notifications
            ],
            [row.id for row in notifications],
        )

    def _run_now(self) -> None:
        if not self.scheduler.request_scan("manual"):
            QMessageBox.information(self, "Bevakning pågår", "En körning pågår redan.")
            return
        self.run_button.setEnabled(False)
        self.scheduler.scan_finished.connect(self._scan_finished)

    def _scan_finished(self, _run_id: str) -> None:
        self.run_button.setEnabled(True)
        self.scheduler.scan_finished.disconnect(self._scan_finished)
        self.refresh()

    def _acknowledge(self) -> None:
        row = self.notifications_table.currentRow()
        item = self.notifications_table.item(row, 0) if row >= 0 else None
        if item:
            self.repository.acknowledge(str(item.data(Qt.ItemDataRole.UserRole)))
            self.refresh()
