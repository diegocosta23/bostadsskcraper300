"""Honest empty-state pages for features delivered in later phases."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class PlaceholderPage(QWidget):
    """A labelled, non-interactive empty state without simulated product data."""

    def __init__(self, title: str, description: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PlaceholderPage")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)

        heading = QLabel(title)
        heading.setObjectName("PageTitle")
        heading.setAccessibleName(f"Sidrubrik: {title}")
        layout.addWidget(heading)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(24, 24, 24, 24)
        panel_layout.setSpacing(10)

        state = QLabel("Inte tillgängligt ännu")
        state.setObjectName("Eyebrow")
        detail = QLabel(description)
        detail.setObjectName("Muted")
        detail.setWordWrap(True)
        detail.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        panel_layout.addWidget(state)
        panel_layout.addWidget(detail)
        panel_layout.addStretch(1)
        layout.addWidget(panel, 1)
