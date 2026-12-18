"""Decision log: one JSON line per decision the layer makes."""

import json
import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("auth.decisions")


def utc_now() -> datetime:
    """The current time in UTC."""
    return datetime.now(UTC)


class DecisionLog:
    """Writes every decision to the logger, and appends it to a JSON-lines file when given one."""

    def __init__(self, path: Path | None = None, now: Callable[[], datetime] = utc_now) -> None:
        """Create a log.

        Args:
            path: The JSON-lines file to append to; None logs to the logger only.
            now: The clock, replaceable in tests.
        """
        self.path = path
        self._now = now
        self._lock = threading.Lock()

    def record(self, kind: str, user: str, **details: Any) -> dict[str, Any]:
        """Log one decision.

        Args:
            kind: read, write, explain, refresh, reset, lookup_failed or violation.
            user: Whose decision it is; "*" when it concerns everyone.
            **details: Further fields of the entry; values JSON cannot hold are written as text.

        Returns:
            The entry as written.
        """
        entry = {"at": self._now().isoformat(), "kind": kind, "user": user, **details}
        line = json.dumps(entry, default=str)
        logger.info(line)
        if self.path is not None:
            # A log that cannot be written is reported, not allowed to stop the decision itself.
            try:
                with self._lock:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    with self.path.open("a", encoding="utf-8") as file:
                        file.write(line + "\n")
            except OSError as error:
                logger.error("decision log %s could not be written: %s", self.path, error)
        return entry
