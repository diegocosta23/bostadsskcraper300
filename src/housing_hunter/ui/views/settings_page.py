"""Editable search and application settings page."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.config.settings import AppSettings, SettingsStore

NOTIFICATION_LABELS = {
    "new_apartments": "Nya verifierade bostäder",
    "new_landlords": "Nya hyresvärdar",
    "off_market": "Nya off-market-tips",
    "referrals": "Nya hänvisningar",
    "application_followups": "Uppföljning av inskickade ansökningar",
    "availability_changes": "Ändrad tillgänglighet",
    "failed_scans": "Misslyckade bevakningskörningar",
}


def _choice(items: tuple[tuple[str, str], ...], selected: str) -> QComboBox:
    combo = QComboBox()
    for label, value in items:
        combo.addItem(label, value)
    index = combo.findData(selected)
    if index >= 0:
        combo.setCurrentIndex(index)
    return combo


class SettingsPage(QWidget):
    """Form for persisting validated criteria without touching the database."""

    def __init__(
        self,
        settings_store: SettingsStore,
        settings: AppSettings,
        on_saved: Callable[[AppSettings], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings_store = settings_store
        self.settings = settings
        self.on_saved = on_saved
        self.setObjectName("SettingsPage")
        self._build_form()
        self.set_settings(settings)

    def _build_form(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(16)

        title = QLabel("Inställningar")
        title.setObjectName("PageTitle")
        outer.addWidget(title)

        intro = QLabel(
            "Sökkraven sparas lokalt. Okända annonsuppgifter förblir overifierade "
            "och inkomst-, anställnings- eller kreditkrav diskvalificerar inte automatiskt."
        )
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        outer.addWidget(intro)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        contents = QWidget()
        contents_layout = QVBoxLayout(contents)
        contents_layout.setContentsMargins(2, 2, 8, 2)
        contents_layout.setSpacing(14)

        search_panel, search_form = self._section("Sökområde och krav")
        search_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        search_form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        search_form.setHorizontalSpacing(24)
        search_form.setVerticalSpacing(12)

        self.locations_input = QLineEdit()
        self.locations_input.setObjectName("settingsLocations")
        self.locations_input.setPlaceholderText("Solna, Sundbyberg")
        self.locations_input.setAccessibleName("Sökområden, kommaseparerade")
        search_form.addRow("Områden", self.locations_input)

        self.max_cost_input = QSpinBox()
        self.max_cost_input.setObjectName("settingsMaxCost")
        self.max_cost_input.setRange(1, 100_000)
        self.max_cost_input.setSuffix(" kr/mån")
        search_form.addRow("Maximal månadskostnad", self.max_cost_input)

        room_row = QWidget()
        room_layout = QHBoxLayout(room_row)
        room_layout.setContentsMargins(0, 0, 0, 0)
        room_layout.setSpacing(8)
        self.min_rooms_input = QSpinBox()
        self.min_rooms_input.setObjectName("settingsMinRooms")
        self.min_rooms_input.setRange(1, 20)
        self.max_rooms_input = QSpinBox()
        self.max_rooms_input.setObjectName("settingsMaxRooms")
        self.max_rooms_input.setRange(1, 20)
        room_layout.addWidget(QLabel("Minst"))
        room_layout.addWidget(self.min_rooms_input)
        room_layout.addWidget(QLabel("Högst"))
        room_layout.addWidget(self.max_rooms_input)
        room_layout.addStretch(1)
        search_form.addRow("Antal rum", room_row)

        self.contract_input = _choice(
            (("Förstahand", "first_hand"), ("Alla uthyrningsformer", "any")),
            "first_hand",
        )
        self.contract_input.setObjectName("settingsContractType")
        search_form.addRow("Uthyrningsform", self.contract_input)

        self.duration_input = _choice(
            (("Tillsvidare", "indefinite"), ("Alla avtalstider", "any")), "indefinite"
        )
        self.duration_input.setObjectName("settingsDurationType")
        search_form.addRow("Avtalstid", self.duration_input)

        self.queue_input = QCheckBox("Köpoäng eller kötid kan krävas")
        self.queue_input.setObjectName("settingsQueueRequirement")
        search_form.addRow("Kökrav", self.queue_input)

        self.move_in_input = _choice(
            (
                ("Så snart som möjligt", "as_soon_as_possible"),
                ("Flexibelt inflyttningsdatum", "flexible"),
            ),
            "as_soon_as_possible",
        )
        self.move_in_input.setObjectName("settingsMoveIn")
        search_form.addRow("Inflyttning", self.move_in_input)
        contents_layout.addWidget(search_panel)

        weights_panel, weights_form = self._section("Poängvikter")
        weight_descriptions = (
            ("queue_free", "Köpoäng krävs inte"),
            ("rent_vs_budget", "Hyra inom budget"),
            ("immediate_availability", "Snabb inflyttning"),
            ("confirmed_contract", "Förstahand och tillsvidare"),
            ("direct_landlord_contact", "Direktkontakt med hyresvärd"),
            ("verified_application_procedure", "Verifierad ansökningsväg"),
            ("publication_recency", "Färsk annons"),
            ("room_fit", "Rätt antal rum"),
        )
        self.weight_inputs: dict[str, QSpinBox] = {}
        for key, label in weight_descriptions:
            weight = QSpinBox()
            weight.setObjectName(f"scoreWeight_{key}")
            weight.setRange(0, 100)
            weight.setSuffix(" poäng")
            self.weight_inputs[key] = weight
            weights_form.addRow(label, weight)
        weight_note = QLabel("Vikterna ska tillsammans summera till 100 poäng.")
        weight_note.setObjectName("Muted")
        weights_form.addRow(weight_note)
        contents_layout.addWidget(weights_panel)

        monitoring_panel, monitoring_form = self._section("Bevakning")
        monitoring_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        monitoring_form.setHorizontalSpacing(24)
        monitoring_form.setVerticalSpacing(12)

        self.scan_interval_input = QSpinBox()
        self.scan_interval_input.setObjectName("settingsScanInterval")
        self.scan_interval_input.setRange(1, 168)
        self.scan_interval_input.setSuffix(" timmar")
        monitoring_form.addRow("Intervall", self.scan_interval_input)

        self.stale_after_input = QSpinBox()
        self.stale_after_input.setObjectName("settingsStaleAfter")
        self.stale_after_input.setRange(1, 90)
        self.stale_after_input.setSuffix(" dagar")
        monitoring_form.addRow("Markera annons som overifierad efter", self.stale_after_input)

        timezone = QLabel(self.settings.timezone)
        timezone.setObjectName("settingsTimezone")
        monitoring_form.addRow("Tidszon", timezone)
        contents_layout.addWidget(monitoring_panel)

        notifications_panel, notifications_form = self._section("Notiser")
        self.notification_inputs: dict[str, QCheckBox] = {}
        for key, label in NOTIFICATION_LABELS.items():
            checkbox = QCheckBox(label)
            checkbox.setObjectName(f"notification_{key}")
            self.notification_inputs[key] = checkbox
            notifications_form.addRow(checkbox)
        contents_layout.addWidget(notifications_panel)
        contents_layout.addStretch(1)

        scroll.setWidget(contents)
        outer.addWidget(scroll, 1)

        actions = QHBoxLayout()
        actions.addStretch(1)
        self.reset_button = QPushButton("Återställ standardvärden")
        self.reset_button.setObjectName("SecondaryButton")
        self.reset_button.setAccessibleName("Återställ standardvärden")
        self.reset_button.clicked.connect(self.reset_to_defaults)
        actions.addWidget(self.reset_button)
        self.save_button = QPushButton("Spara inställningar")
        self.save_button.setObjectName("saveSettings")
        self.save_button.clicked.connect(self.save_settings)
        actions.addWidget(self.save_button)
        outer.addLayout(actions)

        self.feedback_label = QLabel("")
        self.feedback_label.setObjectName("settingsFeedback")
        self.feedback_label.setWordWrap(True)
        outer.addWidget(self.feedback_label)

    @staticmethod
    def _section(title: str) -> tuple[QFrame, QFormLayout]:
        panel = QFrame()
        panel.setObjectName("Panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 18, 20, 20)
        layout.setSpacing(14)
        heading = QLabel(title)
        heading.setObjectName("Eyebrow")
        layout.addWidget(heading)
        form_widget = QWidget()
        form_widget.setObjectName("SettingsForm")
        form = QFormLayout(form_widget)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(12)
        layout.addWidget(form_widget)
        return panel, form

    def set_settings(self, settings: AppSettings) -> None:
        """Populate the form from a validated settings value."""
        self.settings = settings
        self.locations_input.setText(", ".join(settings.locations))
        self.max_cost_input.setValue(settings.max_monthly_cost_sek)
        self.min_rooms_input.setValue(settings.min_rooms)
        self.max_rooms_input.setValue(settings.max_rooms)
        self.contract_input.setCurrentIndex(self.contract_input.findData(settings.contract_type))
        self.duration_input.setCurrentIndex(self.duration_input.findData(settings.duration_type))
        self.queue_input.setChecked(settings.queue_points_required)
        self.move_in_input.setCurrentIndex(self.move_in_input.findData(settings.move_in_preference))
        self.scan_interval_input.setValue(settings.scan_interval_hours)
        self.stale_after_input.setValue(settings.stale_after_days)
        for key, weight in self.weight_inputs.items():
            weight.setValue(settings.score_weights[key])
        for key, checkbox in self.notification_inputs.items():
            checkbox.setChecked(settings.notification_preferences[key])

    def reset_to_defaults(self) -> None:
        """Reset the controls to product defaults without saving automatically."""
        self.set_settings(AppSettings())
        self.feedback_label.setText("Standardvärden visas. Spara för att tillämpa dem.")

    def save_settings(self) -> None:
        """Validate the edited controls, persist them, then notify the main window."""
        locations = tuple(
            area.strip() for area in self.locations_input.text().split(",") if area.strip()
        )
        try:
            updated = replace(
                self.settings,
                locations=locations,
                max_monthly_cost_sek=self.max_cost_input.value(),
                min_rooms=self.min_rooms_input.value(),
                max_rooms=self.max_rooms_input.value(),
                contract_type=str(self.contract_input.currentData()),
                duration_type=str(self.duration_input.currentData()),
                queue_points_required=self.queue_input.isChecked(),
                move_in_preference=str(self.move_in_input.currentData()),
                scan_interval_hours=self.scan_interval_input.value(),
                stale_after_days=self.stale_after_input.value(),
                score_weights={key: weight.value() for key, weight in self.weight_inputs.items()},
                notification_preferences={
                    key: checkbox.isChecked() for key, checkbox in self.notification_inputs.items()
                },
            )
            self.settings_store.save(updated)
        except (OSError, ValueError) as exc:
            self.feedback_label.setStyleSheet("color: #fca5a5;")
            if isinstance(exc, OSError):
                reason = "Kontrollera att inställningsfilen kan skrivas."
            elif "Score weights" in str(exc):
                reason = "Poängvikterna måste tillsammans summera till 100."
            elif "location" in str(exc).lower():
                reason = "Ange minst ett sökområde, separerat med kommatecken."
            elif "room range" in str(exc).lower():
                reason = "Kontrollera intervallet för antal rum."
            else:
                reason = "Kontrollera att sök- och bevakningsvärdena är giltiga."
            self.feedback_label.setText(f"Inställningarna kunde inte sparas: {reason}")
            return

        self.settings = updated
        self.feedback_label.setStyleSheet("color: #86efac;")
        self.feedback_label.setText("Inställningarna har sparats lokalt.")
        if self.on_saved is not None:
            self.on_saved(updated)
