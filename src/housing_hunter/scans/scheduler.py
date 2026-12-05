"""Non-overlapping Qt timer scheduler with database work off the UI thread."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock

from PySide6.QtCore import QObject, QTimer, Signal

from housing_hunter.scans.service import ScanCoordinator


class _Completion(QObject):
    finished = Signal(str)


class ScanScheduler(QObject):
    """Run while the desktop app is open; stop and join cleanly on shutdown."""

    scan_finished = Signal(str)

    def __init__(self, coordinator: ScanCoordinator, *, interval_hours: int = 3) -> None:
        super().__init__()
        if not 1 <= interval_hours <= 168:
            raise ValueError("interval_hours must be between 1 and 168")
        self.coordinator = coordinator
        self.interval_ms = interval_hours * 60 * 60 * 1000
        self.timer = QTimer(self)
        self.timer.setInterval(self.interval_ms)
        self.timer.timeout.connect(lambda: self.request_scan("scheduled"))
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="housing-scan")
        self._lock = Lock()
        self._future: Future[str] | None = None
        self._completion = _Completion()
        self._completion.finished.connect(self._finished)
        self.last_run_id: str | None = None

    @property
    def running(self) -> bool:
        with self._lock:
            return self._future is not None and not self._future.done()

    def start(self) -> None:
        if self.timer.isActive():
            return
        self.timer.start()
        if self.coordinator.should_catch_up(interval_hours=max(1, self.interval_ms // 3_600_000)):
            self.request_scan("startup_catchup")

    def update_interval_hours(self, interval_hours: int) -> None:
        """Apply a persisted interval change without starting another scan."""
        if not 1 <= interval_hours <= 168:
            raise ValueError("interval_hours must be between 1 and 168")
        self.interval_ms = interval_hours * 60 * 60 * 1000
        self.timer.setInterval(self.interval_ms)

    def request_scan(self, trigger: str = "manual") -> bool:
        with self._lock:
            if self._future is not None and not self._future.done():
                return False
            future = self._executor.submit(self.coordinator.run, trigger=trigger)
            self._future = future
        future.add_done_callback(self._notify_completion)
        return True

    def _notify_completion(self, future: Future[str]) -> None:
        try:
            result = future.result()
        except Exception as exc:  # noqa: BLE001
            result = f"error:{type(exc).__name__}"
        self._completion.finished.emit(result)

    def _finished(self, run_id: str) -> None:
        self.last_run_id = run_id
        self.scan_finished.emit(run_id)

    def stop(self) -> None:
        self.timer.stop()
        with self._lock:
            future = self._future
        if future is not None and not future.done():
            future.cancel()
            try:
                future.result(timeout=30)
            except Exception:  # noqa: BLE001
                pass
        self._executor.shutdown(wait=True, cancel_futures=True)
