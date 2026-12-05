"""Overview of real monitoring state and currently saved search criteria."""

from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget

from housing_hunter.config.settings import AppSettings


class DashboardPage(QWidget):
    """Show actual inactive monitoring state and the user's configured criteria."""

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DashboardPage")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(18)

        title = QLabel("Översikt")
        title.setObjectName("PageTitle")
        outer.addWidget(title)

        status_panel = QFrame()
        status_panel.setObjectName("Panel")
        status_layout = QVBoxLayout(status_panel)
        status_layout.setContentsMargins(20, 18, 20, 20)
        status_layout.setSpacing(8)
        status_heading = QLabel("Bevakning inaktiv")
        status_heading.setObjectName("Eyebrow")
        status_detail = QLabel(
            "Ingen extern källa kontrolleras. Källbevakning är inte tillgänglig ännu."
        )
        status_detail.setObjectName("Muted")
        status_detail.setWordWrap(True)
        status_layout.addWidget(status_heading)
        status_layout.addWidget(status_detail)
        outer.addWidget(status_panel)

        criteria_panel = QFrame()
        criteria_panel.setObjectName("Panel")
        criteria_layout = QVBoxLayout(criteria_panel)
        criteria_layout.setContentsMargins(20, 18, 20, 20)
        criteria_layout.setSpacing(14)
        criteria_heading = QLabel("Dina sökkrav")
        criteria_heading.setObjectName("Eyebrow")
        criteria_layout.addWidget(criteria_heading)
        grid = QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(12)
        self.locations_value = QLabel()
        self.locations_value.setObjectName("dashboardLocations")
        self.cost_value = QLabel()
        self.cost_value.setObjectName("dashboardMaxCost")
        self.rooms_value = QLabel()
        self.rooms_value.setObjectName("dashboardRooms")
        self.contract_value = QLabel()
        self.contract_value.setObjectName("dashboardContract")
        for row, (label, value) in enumerate(
            (
                ("Områden", self.locations_value),
                ("Maximal månadskostnad", self.cost_value),
                ("Antal rum", self.rooms_value),
                ("Avtal", self.contract_value),
            )
        ):
            label_widget = QLabel(label)
            label_widget.setObjectName("Muted")
            grid.addWidget(label_widget, row, 0)
            grid.addWidget(value, row, 1)
        criteria_layout.addLayout(grid)
        outer.addWidget(criteria_panel)
        outer.addStretch(1)
        self.set_settings(settings)

    def set_settings(self, settings: AppSettings) -> None:
        """Refresh the summary when the settings view saves changes."""
        self.locations_value.setText(", ".join(settings.locations))
        self.cost_value.setText(f"{settings.max_monthly_cost_sek:,} kr/mån".replace(",", " "))
        self.rooms_value.setText(f"{settings.min_rooms}–{settings.max_rooms} rum")
        contract = "Förstahand" if settings.contract_type == "first_hand" else "Alla former"
        duration = "tillsvidare" if settings.duration_type == "indefinite" else "alla avtalstider"
        self.contract_value.setText(f"{contract}, {duration}")
