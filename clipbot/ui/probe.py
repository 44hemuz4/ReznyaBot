"""A single-flight diagnostic probe; never block Qt's GUI event loop."""
from __future__ import annotations
import threading
from PySide6.QtCore import QObject, Signal, Qt, Slot

class BackgroundProbe(QObject):
    finished = Signal(object, object)

    def __init__(self, parent, apply_result):
        super().__init__(parent)
        self.thread = None
        self.cancelled = threading.Event()
        self._apply = apply_result
        self.finished.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def isRunning(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self, probe):
        if self.cancelled.is_set() or self.isRunning():
            return False
        def run():
            result = error = None
            try:
                result = probe(self.cancelled)
            except Exception as exc:
                error = str(exc)
            if not self.cancelled.is_set():
                try: self.finished.emit(result, error)
                except RuntimeError: pass  # Qt may have already been destroyed
        self.thread = threading.Thread(target=run, daemon=True, name="ReznyaBot-ui-probe")
        self.thread.start()
        return True

    @Slot(object, object)
    def _deliver(self, result, error):
        if not self.cancelled.is_set():
            self._apply(result, error)

    def cancel(self):
        self.cancelled.set()
