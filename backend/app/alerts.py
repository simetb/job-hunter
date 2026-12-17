"""Alerts for the person: a search that finished, a batch of applications that needs them.

The web app polls them and shows them; `desktop`, set by the launcher, also shows them outside the
browser, so they are seen with the window minimised or closed.
"""

import threading
import uuid
from collections.abc import Callable
from typing import Any

from .persistence import now

MAX_ALERTS = 100

# kind, already rendered text in the interface language
DesktopNotifier = Callable[[str, str], object]


class Alerts:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: list[dict[str, Any]] = []
        self.desktop: DesktopNotifier | None = None
        self.render: Callable[[str, dict[str, Any]], str] = lambda kind, values: kind

    def add(self, kind: str, **values: Any) -> dict[str, Any]:
        """`kind` names the message; the web app and `render` turn it into text in the chosen language."""
        alert = {"id": uuid.uuid4().hex, "kind": kind, "values": values, "created": now(), "seen": False}
        with self._lock:
            self._items = [*self._items, alert][-MAX_ALERTS:]
        if self.desktop:
            try:
                self.desktop(kind, self.render(kind, values))
            except Exception:  # noqa: BLE001 - a notification must never break the work that raised it
                pass
        return alert

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(a) for a in self._items]

    def mark_seen(self, alert_id: str) -> bool:
        with self._lock:
            for alert in self._items:
                if alert["id"] == alert_id:
                    alert["seen"] = True
                    return True
        return False
