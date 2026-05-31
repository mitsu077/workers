"""Background polling thread that fetches snapshots on a fixed interval.

The thread never touches Tkinter directly; it only pushes results onto a
``queue.Queue`` which the GUI drains from the main thread. This keeps all UI
updates on the main thread, as Tkinter requires.
"""

from __future__ import annotations

import queue
import threading

from .api import ApiError, SupportXmrClient


class Poller(threading.Thread):
    def __init__(
        self,
        client: SupportXmrClient,
        address: str,
        interval: float,
        out_queue: "queue.Queue",
    ):
        super().__init__(daemon=True)
        self.client = client
        self.address = address
        self.interval = max(5.0, float(interval))
        self.out_queue = out_queue
        self._stop = threading.Event()
        self._wake = threading.Event()

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                snapshot = self.client.fetch_snapshot(self.address)
                if not self._stop.is_set():
                    self.out_queue.put(("snapshot", snapshot))
            except ApiError as exc:
                if not self._stop.is_set():
                    self.out_queue.put(("error", str(exc)))
            except Exception as exc:  # pragma: no cover - defensive
                if not self._stop.is_set():
                    self.out_queue.put(("error", f"Unexpected error: {exc}"))
            # Sleep until the interval elapses, or until woken / stopped early.
            self._wake.wait(self.interval)
            self._wake.clear()

    def refresh_now(self) -> None:
        """Trigger an immediate poll without waiting for the interval."""
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
