"""Main window, navigation, and honest page states."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from housing_hunter.applications.repository import ApplicationRepository
from housing_hunter.config.settings import AppSettings, SettingsStore
from housing_hunter.discovery.repository import DiscoveryRepository
from housing_hunter.landlords.repository import LandlordRepository
from housing_hunter.listings.repository import ListingRepository
from housing_hunter.network.repository import NetworkRepository
from housing_hunter.scans.repository import MonitoringRepository
from housing_hunter.scans.scheduler import ScanScheduler
from housing_hunter.sources.registry import SourceRegistry
from housing_hunter.ui.views.applications_page import ApplicationsPage
from housing_hunter.ui.views.dashboard_page import DashboardPage
from housing_hunter.ui.views.discovery_page import DiscoveryPage
from housing_hunter.ui.views.landlords_page import LandlordsPage
from housing_hunter.ui.views.listings_page import ListingsPage
from housing_hunter.ui.views.monitoring_page import MonitoringPage
from housing_hunter.ui.views.network_page import NetworkPage
from housing_hunter.ui.views.opportunities_page import OpportunitiesPage
from housing_hunter.ui.views.placeholder_page import PlaceholderPage
from housing_hunter.ui.views.settings_page import SettingsPage
from housing_hunter.ui.views.sources_page import SourcesPage

NAVIGATION_ITEMS: tuple[tuple[str, str], ...] = (
    ("Översikt", "Aktuell bevakningsstatus och dina viktigaste sökinställningar."),
    ("Alla annonser", "Sök, filtrera och granska sparade annonser."),
    ("Nya möjligheter", "Granska verifierade, ogranskade och uteslutna annonser samt tips."),
    ("Upptäcktsmotor", "Lägg till manuella källtips för senare granskning."),
    ("Nätverk", "Kontakter, hänvisningar, uppföljningar och off-market-tips."),
    ("Hyresvärdar", "Lokalt register över hyresvärdar och verifierade företagskontakter."),
    ("Kontakter", "Lokalt kontaktregister med uppföljningsdatum."),
    ("Referenser", "Hänvisningar och uppföljningshistorik."),
    ("Ansökningar", "Granska utkast, godkänn exakt innehåll och planera uppföljning."),
    ("Källor", "Granska källornas åtkomstmetod, villkor och robots-status."),
    ("Händelselogg", "Här visas verkliga händelser från bevakningen."),
    ("Inställningar", "Ändra sökområde, krav och bevakningsintervall."),
)


class MainWindow(QMainWindow):
    """Dark monitoring-dashboard shell with 12 Swedish navigation destinations."""

    def __init__(
        self,
        settings_store: SettingsStore,
        settings: AppSettings,
        listing_repository: ListingRepository | None = None,
        discovery_repository: DiscoveryRepository | None = None,
        source_registry: SourceRegistry | None = None,
        network_repository: NetworkRepository | None = None,
        landlord_repository: LandlordRepository | None = None,
        application_repository: ApplicationRepository | None = None,
        monitoring_repository: MonitoringRepository | None = None,
        scan_scheduler: ScanScheduler | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings_store = settings_store
        self.settings = settings
        self.listing_repository = listing_repository
        self.discovery_repository = discovery_repository
        self.source_registry = source_registry
        self.network_repository = network_repository
        self.landlord_repository = landlord_repository
        self.application_repository = application_repository
        self.monitoring_repository = monitoring_repository
        self.scan_scheduler = scan_scheduler
        self.listings_page: ListingsPage | None = None
        self.setObjectName("HousingHunterMainWindow")
        self.setWindowTitle("Housing Hunter")
        self.setMinimumSize(980, 650)
        self.resize(1280, 820)
        self._build_shell()

    def _build_shell(self) -> None:
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.setCentralWidget(root)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(238)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(16, 20, 14, 16)
        sidebar_layout.setSpacing(14)

        brand = QLabel("HOUSING HUNTER")
        brand.setObjectName("Brand")
        subtitle = QLabel("BOSTADSÖVERVAKNING")
        subtitle.setObjectName("Eyebrow")
        sidebar_layout.addWidget(brand)
        sidebar_layout.addWidget(subtitle)

        self.navigation = QListWidget()
        self.navigation.setObjectName("Navigation")
        self.navigation.setAccessibleName("Huvudnavigation")
        self.navigation.setSpacing(1)
        for label, _description in NAVIGATION_ITEMS:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, label)
            self.navigation.addItem(item)
        sidebar_layout.addWidget(self.navigation, 1)

        version = QLabel("DATA LAGRAS LOKALT")
        version.setObjectName("Muted")
        sidebar_layout.addWidget(version)
        root_layout.addWidget(sidebar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 20, 24, 20)
        content_layout.setSpacing(18)

        header = QFrame()
        header.setObjectName("Header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 12, 18, 12)
        header_layout.setSpacing(12)
        header_label = QLabel("SOLNA  /  SUNDBYBERG")
        header_label.setObjectName("Eyebrow")
        header_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.status_label = QLabel("Bevakning inaktiv")
        self.status_label.setObjectName("StatusPill")
        self.status_label.setAccessibleName("Bevakningsstatus: inaktiv")
        header_layout.addWidget(header_label)
        header_layout.addWidget(self.status_label, 0, Qt.AlignmentFlag.AlignRight)
        content_layout.addWidget(header)

        self.pages = QStackedWidget()
        self.pages.setObjectName("ContentPages")
        self.settings_page: SettingsPage | None = None
        self.dashboard_page: DashboardPage | None = None
        for label, description in NAVIGATION_ITEMS:
            if label == "Översikt":
                self.dashboard_page = DashboardPage(self.settings)
                self.pages.addWidget(self.dashboard_page)
            elif (
                label == "Nya möjligheter"
                and self.listing_repository is not None
                and self.network_repository is not None
            ):
                self.pages.addWidget(
                    OpportunitiesPage(self.listing_repository, self.network_repository)
                )
            elif label == "Alla annonser" and self.listing_repository is not None:
                self.listings_page = ListingsPage(
                    self.listing_repository,
                    settings=self.settings,
                    on_prepare_application=(
                        self._prepare_application
                        if self.application_repository is not None
                        else None
                    ),
                )
                self.pages.addWidget(self.listings_page)
            elif label == "Upptäcktsmotor" and self.discovery_repository is not None:
                self.pages.addWidget(DiscoveryPage(self.discovery_repository))
            elif label == "Källor" and self.source_registry is not None:
                self.pages.addWidget(SourcesPage(self.source_registry))
            elif label == "Hyresvärdar" and self.landlord_repository is not None:
                self.pages.addWidget(LandlordsPage(self.landlord_repository))
            elif label == "Ansökningar" and self.application_repository is not None:
                self.pages.addWidget(
                    ApplicationsPage(self.application_repository, timezone=self.settings.timezone)
                )
            elif (
                label == "Händelselogg"
                and self.monitoring_repository is not None
                and self.scan_scheduler is not None
            ):
                self.pages.addWidget(
                    MonitoringPage(self.monitoring_repository, self.scan_scheduler)
                )
            elif (
                label in {"Nätverk", "Kontakter", "Referenser"}
                and self.network_repository is not None
            ):
                self.pages.addWidget(NetworkPage(self.network_repository))
            elif label == "Inställningar":
                self.settings_page = SettingsPage(
                    settings_store=self.settings_store,
                    settings=self.settings,
                    on_saved=self._on_settings_saved,
                )
                self.pages.addWidget(self.settings_page)
            else:
                self.pages.addWidget(PlaceholderPage(label, description))
        content_layout.addWidget(self.pages, 1)
        root_layout.addWidget(content, 1)

        self.navigation.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.navigation.setCurrentRow(0)

    def _on_settings_saved(self, settings: AppSettings) -> None:
        self.settings = settings
        if self.scan_scheduler is not None:
            self.scan_scheduler.coordinator.settings = settings
            self.scan_scheduler.update_interval_hours(settings.scan_interval_hours)
        if self.listings_page is not None:
            self.listings_page.settings = settings
        if self.landlord_repository is not None:
            self.landlord_repository.notification_preferences = settings.notification_preferences
        if self.network_repository is not None:
            self.network_repository.notification_preferences = settings.notification_preferences
        if self.dashboard_page is not None:
            self.dashboard_page.set_settings(settings)

    def _prepare_application(self, listing_id: str) -> None:
        """Create a draft from a selected listing and open it for user review."""
        if self.application_repository is None:
            return
        try:
            application_id = self.application_repository.create_draft(listing_id)
        except ValueError as exc:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(self, "Utkastet kunde inte skapas", str(exc))
            return
        application_page = self.pages.widget(8)
        if isinstance(application_page, ApplicationsPage):
            application_page.refresh(select_application=application_id)
        self.navigation.setCurrentRow(8)
