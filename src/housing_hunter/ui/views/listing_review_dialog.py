"""User review form for listing facts and criterion-level evidence."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.models import EvaluationResult
from housing_hunter.listings.review import (
    ALLOCATION_METHOD_CHOICES,
    HARD_CRITERIA,
    REVIEW_CRITERIA,
    CriterionDecision,
    ListingReviewRecord,
    ListingReviewService,
)

FACT_LABELS = {
    "location": "Område",
    "base_rent_sek": "Grundhyra (kr/mån)",
    "mandatory_charges_sek": "Kända obligatoriska avgifter (kr/mån)",
    "total_cost_sek": "Total månadskostnad (kr/mån)",
    "rooms": "Rum",
    "living_area_sqm": "Boyta (m²)",
    "availability_date": "Tillgänglig från (ÅÅÅÅ-MM-DD)",
    "publication_date": "Publicerad (ÅÅÅÅ-MM-DD)",
    "phone": "Företagstelefon",
    "organizational_email": "Företags-e-post",
    "application_procedure": "Ansökningsförfarande",
    "employment_requirement": "Anställningskrav (visas endast)",
    "income_requirement": "Inkomstkrav (visas endast)",
    "credit_requirement": "Kreditkrav (visas endast)",
    "allocation_method": "Ansöknings-/tilldelningsmetod",
}
CRITERION_LABELS = {
    "location": "Område matchar",
    "budget": "Verifierad totalkostnad inom budget",
    "rooms": "Rätt antal rum",
    "contract": "Förstahandskontrakt",
    "duration": "Tillsvidareavtal",
    "allocation_method": "Tillåten tilldelningsmetod",
    "queue": "Ingen kötid eller köpoäng krävs",
    "availability": "Tillgänglig nu eller snart (poäng)",
    "direct_contact": "Direkt företagskontakt (poäng)",
    "application_procedure": "Ansökningsväg verifierad (poäng)",
    "publication_date": "Publiceringsdatum verifierat (poäng)",
}


def _choice(items: tuple[tuple[str, str | None], ...], selected: str | None) -> QComboBox:
    combo = QComboBox()
    for label, value in items:
        combo.addItem(label, value)
    combo.setCurrentIndex(combo.findData(selected))
    return combo


class ListingReviewDialog(QDialog):
    """Edit user-entered facts and review each criterion with an evidence note."""

    def __init__(
        self,
        service: ListingReviewService,
        record: ListingReviewRecord,
        settings: AppSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.service = service
        self.record = record
        self.settings = settings
        self.setWindowTitle("Granska annons och evidens")
        self.resize(820, 760)
        root = QVBoxLayout(self)
        summary = QLabel(
            "Granskningen sparas som din bedömning. Godkänt eller underkänt kräver en källa "
            "eller kort evidensnotering. Okänt räknas aldrig som godkänt."
        )
        summary.setObjectName("Muted")
        summary.setWordWrap(True)
        root.addWidget(summary)
        source = QLabel(f"Originalkälla: {record.original_url or 'saknas'}")
        source.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        source.setWordWrap(True)
        root.addWidget(source)

        self.tabs = QTabWidget()
        self.fact_controls: dict[str, QLineEdit | QPlainTextEdit] = {}
        self._build_facts_tab()
        self._build_criteria_tab()
        root.addWidget(self.tabs, 1)

        self.result_label = QLabel(
            f"Nuvarande klassificering: {record.match_classification} · poäng: "
            f"{record.match_score if record.match_score is not None else 'ej beräknad'}"
        )
        self.result_label.setObjectName("Muted")
        root.addWidget(self.result_label)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _build_facts_tab(self) -> None:
        page = QWidget()
        form = QFormLayout(page)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        values: dict[str, str | None] = {
            "location": self.record.area,
            "base_rent_sek": str(self.record.base_rent_sek)
            if self.record.base_rent_sek is not None
            else None,
            "mandatory_charges_sek": str(self.record.mandatory_charges_sek)
            if self.record.mandatory_charges_sek is not None
            else None,
            "total_cost_sek": str(self.record.total_cost_sek)
            if self.record.total_cost_sek is not None
            else None,
            "rooms": str(self.record.rooms) if self.record.rooms is not None else None,
            "living_area_sqm": str(self.record.living_area_sqm)
            if self.record.living_area_sqm is not None
            else None,
            "availability_date": self.record.availability_date.isoformat()
            if self.record.availability_date
            else None,
            "publication_date": self.record.publication_date.isoformat()
            if self.record.publication_date
            else None,
            "phone": self.record.phone,
            "organizational_email": self.record.organizational_email,
        }
        for field, label in FACT_LABELS.items():
            if field == "allocation_method":
                continue
            editor: QLineEdit | QPlainTextEdit
            if field == "application_procedure":
                editor = QPlainTextEdit(self.record.application_procedure or "")
                editor.setMaximumHeight(74)
            elif field in {"employment_requirement", "income_requirement", "credit_requirement"}:
                editor = QLineEdit(getattr(self.record, field) or "")
            else:
                editor = QLineEdit(values.get(field) or "")
            editor.setObjectName(f"review_{field}")
            self.fact_controls[field] = editor
            form.addRow(label, editor)

        self.total_cost_verified = QCheckBox(
            "Totalkostnaden är verifierad inklusive obligatoriska avgifter"
        )
        self.total_cost_verified.setObjectName("review_totalCostVerified")
        self.total_cost_verified.setChecked(self.record.total_cost_verified)
        form.addRow("Kostnadsunderlag", self.total_cost_verified)
        self.contract_choice = _choice(
            (("Okänt", None), ("Förstahand", "first_hand"), ("Andrahand", "second_hand")),
            self.record.contract_type,
        )
        self.duration_choice = _choice(
            (("Okänt", None), ("Tillsvidare", "indefinite"), ("Tidsbegränsat", "fixed")),
            self.record.duration_type,
        )
        self.queue_choice = _choice(
            (("Okänt", None), ("Kötid/poäng krävs inte", "not_required"), ("Krävs", "required")),
            self.record.queue_requirement,
        )
        form.addRow("Uthyrningsform", self.contract_choice)
        form.addRow("Avtalstid", self.duration_choice)
        allocation_labels = {
            "direct_application": "Direkt ansökan",
            "expression_of_interest": "Intresseanmälan utan köpoäng",
            "first_come_first_served": "Först till kvarn",
            "lottery": "Lotteri",
            "landlord_selection": "Hyresvärden väljer individuellt",
            "queue_points": "Köpoäng krävs",
            "queue_time": "Kötid krävs",
            "other": "Annan / inte tillåten metod",
        }
        allocation_items = (("Okänt", None),) + tuple(
            (allocation_labels[key], key) for key in sorted(ALLOCATION_METHOD_CHOICES)
        )
        self.allocation_choice = _choice(allocation_items, self.record.allocation_method)
        self.allocation_choice.setObjectName("review_allocationMethod")
        form.addRow(FACT_LABELS["allocation_method"], self.allocation_choice)
        form.addRow("Kökrav", self.queue_choice)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(page)
        self.tabs.addTab(scroll, "Annonsuppgifter")

    def _build_criteria_tab(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(
            "Hårda filter markeras med *. Poängfaktorer påverkar bara rangordningen. "
            "Kopiera inte personuppgifter hit."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.decision_controls: dict[str, QComboBox] = {}
        self.evidence_controls: dict[str, QLineEdit] = {}
        for key in REVIEW_CRITERIA:
            row = QHBoxLayout()
            hard = " *" if key in HARD_CRITERIA else ""
            label = QLabel(CRITERION_LABELS[key] + hard)
            label.setMinimumWidth(255)
            decision = _choice(
                (
                    ("Okänt", EvaluationResult.UNKNOWN.value),
                    ("Godkänt", EvaluationResult.PASS.value),
                    ("Underkänt", EvaluationResult.FAIL.value),
                ),
                self.record.criteria.get(key, CriterionDecision()).result,
            )
            decision.setObjectName(f"review_result_{key}")
            evidence = QLineEdit(self.record.criteria.get(key, CriterionDecision()).evidence)
            evidence.setObjectName(f"review_evidence_{key}")
            evidence.setPlaceholderText("Käll-URL eller kort evidensnotering")
            self.decision_controls[key] = decision
            self.evidence_controls[key] = evidence
            row.addWidget(label)
            row.addWidget(decision)
            row.addWidget(evidence, 1)
            layout.addLayout(row)
        layout.addStretch(1)
        self.tabs.addTab(page, "Kriterier och evidens")

    def _facts(self) -> dict[str, object]:
        def raw(field: str) -> str:
            widget = self.fact_controls[field]
            return (
                widget.toPlainText().strip()
                if isinstance(widget, QPlainTextEdit)
                else widget.text().strip()
            )

        def optional_int(field: str) -> int | None:
            value = raw(field)
            if not value:
                return None
            try:
                return int(value.replace(" ", ""))
            except ValueError as exc:
                raise ValueError(f"{FACT_LABELS[field]} måste vara ett heltal.") from exc

        def optional_date(field: str) -> date | None:
            value = raw(field)
            if not value:
                return None
            try:
                return date.fromisoformat(value)
            except ValueError as exc:
                raise ValueError(f"{FACT_LABELS[field]} måste ha formatet ÅÅÅÅ-MM-DD.") from exc

        try:
            size = (
                float(raw("living_area_sqm").replace(",", ".")) if raw("living_area_sqm") else None
            )
        except ValueError as exc:
            raise ValueError("Boyta måste vara ett tal.") from exc
        return {
            "area": raw("location") or None,
            "base_rent_sek": optional_int("base_rent_sek"),
            "mandatory_charges_sek": optional_int("mandatory_charges_sek"),
            "total_cost_sek": optional_int("total_cost_sek"),
            "total_cost_verified": self.total_cost_verified.isChecked(),
            "rooms": optional_int("rooms"),
            "living_area_sqm": size,
            "contract_type": self.contract_choice.currentData(),
            "duration_type": self.duration_choice.currentData(),
            "allocation_method": self.allocation_choice.currentData(),
            "availability_date": optional_date("availability_date"),
            "publication_date": optional_date("publication_date"),
            "phone": raw("phone") or None,
            "organizational_email": raw("organizational_email") or None,
            "queue_requirement": self.queue_choice.currentData(),
            "application_procedure": raw("application_procedure") or None,
            "employment_requirement": raw("employment_requirement") or None,
            "income_requirement": raw("income_requirement") or None,
            "credit_requirement": raw("credit_requirement") or None,
        }

    def _save(self) -> None:
        decisions = {
            key: CriterionDecision(
                result=str(self.decision_controls[key].currentData()),
                evidence=self.evidence_controls[key].text(),
            )
            for key in REVIEW_CRITERIA
        }
        try:
            classification, score = self.service.save(
                self.record.id,
                facts=self._facts(),
                decisions=decisions,
                settings=self.settings,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Granskningen kunde inte sparas", str(exc))
            return
        self.result_label.setText(f"Sparad klassificering: {classification} · poäng: {score}")
        self.accept()
