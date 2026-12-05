"""Read-only source registry view with explicit policy and approval state."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.database.models import SourceAccessMethod, SourceStatus
from housing_hunter.sources.registry import SourceRegistry

ACCESS_LABELS = {
    SourceAccessMethod.OFFICIAL_API: "Officiellt API",
    SourceAccessMethod.FEED: "Flöde",
    SourceAccessMethod.EMAIL_ALERT: "E-postavisering",
    SourceAccessMethod.PERMITTED_HTML: "Tillåten HTML",
    SourceAccessMethod.MANUAL: "Manuell",
    SourceAccessMethod.FORBIDDEN: "Förbjuden",
}
STATUS_LABELS = {
    SourceStatus.DISCOVERED: "Upptäckt · ej godkänd",
    SourceStatus.APPROVED: "Godkänd",
    SourceStatus.DISABLED: "Inaktiverad",
}


class SourcesPage(QWidget):
    """Display sources and their review trail; this phase does not approve any source."""

    def __init__(self, registry: SourceRegistry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.registry = registry
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        heading = QLabel("Källor")
        heading.setObjectName("PageTitle")
        layout.addWidget(heading)
        notice = QLabel(
            "Källor som lagts till manuellt visas här som ogranskade. Ingen källa hämtas "
            "automatiskt i den här fasen."
        )
        notice.setObjectName("Muted")
        notice.setWordWrap(True)
        layout.addWidget(notice)
        action_row = QHBoxLayout()
        action_row.addStretch(1)
        refresh = QPushButton("Uppdatera")
        refresh.setObjectName("SecondaryButton")
        refresh.clicked.connect(self.reload)
        action_row.addWidget(refresh)
        layout.addLayout(action_row)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            (
                "Namn",
                "Kategori",
                "Åtkomst",
                "Status",
                "Villkor granskade",
                "Robots",
                "Ursprunglig URL",
            )
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 1)
        self.reload()

    def reload(self) -> None:
        sources = self.registry.list_sources()
        self.table.setRowCount(len(sources))
        for row, source in enumerate(sources):
            values = (
                source.name,
                source.category,
                ACCESS_LABELS.get(source.access_method, source.access_method.value),
                STATUS_LABELS.get(source.status, source.status.value),
                _review_value(source.terms_checked_at, source.terms_allow_automation),
                _review_value(source.robots_checked_at, source.robots_result),
                source.original_url,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 3 and source.status != SourceStatus.APPROVED:
                    item.setData(Qt.ItemDataRole.ToolTipRole, "Automatiserad hämtning är spärrad.")
                self.table.setItem(row, column, item)
            terms_item = self.table.item(row, 4)
            robots_item = self.table.item(row, 5)
            if terms_item is not None:
                terms_item.setToolTip(source.terms_summary or "Villkor har inte sammanfattats.")
            if robots_item is not None:
                robots_item.setToolTip(source.robots_result or "Robots har inte kontrollerats.")
        self.table.resizeColumnsToContents()


def _review_value(timestamp: datetime | None, result: str | bool | None) -> str:
    if timestamp is None:
        return "Inte granskad"
    if isinstance(result, bool):
        value = "Automation tillåten" if result else "Automation ej tillåten"
    else:
        value = result or "Okänt"
    return f"{timestamp:%Y-%m-%d} · {value}"
