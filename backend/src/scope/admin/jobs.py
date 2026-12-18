"""Index or remove uploaded documents in the background, one job at a time."""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Literal

from auth import Attributes

from scope.indexing import HeldBack, check_entry, index_document, purge, remove_document
from scope.retrieval import Embedder
from scope.settings import Settings

logger = logging.getLogger("scope")


@dataclass(frozen=True)
class JobStatus:
    """The state of the current or last ingestion job."""

    state: Literal["idle", "running", "finished", "failed"] = "idle"
    action: Literal["index", "remove", "reset"] | None = None
    document: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    outcome: str = ""


class IndexingJob:
    """One job at a time, so two admins never write the same document at once."""

    def __init__(
        self, settings: Settings, collection: Any, embedder: Embedder, attributes: Attributes
    ) -> None:
        """Create an idle job runner.

        Args:
            settings: The application settings.
            collection: The open Chroma collection, shared with search.
            embedder: The embedding client.
            attributes: The document attributes tags are checked against.
        """
        self._settings = settings
        self._attributes = attributes
        self._collection = collection
        self._embedder = embedder
        self._lock = threading.Lock()
        self._status = JobStatus()

    def status(self) -> JobStatus:
        """The current or last job's status."""
        with self._lock:
            return self._status

    def start_index(self, name: str, tags: dict[str, list[str]]) -> bool:
        """Index one document in the background.

        Args:
            name: The stored document name.
            tags: Its tags.

        Returns:
            False if another job is running, in which case nothing starts.
        """
        return self._start("index", name, lambda: self._index(name, tags))

    def start_remove(self, name: str, then: Callable[[], None]) -> bool:
        """Remove a document's passages in the background, then run `then`.

        Args:
            name: The stored document name.
            then: Deletes the file and its entry once the passages are gone.

        Returns:
            False if another job is running, in which case nothing starts.
        """

        def work() -> str:
            removed = remove_document(self._collection, name)
            then()
            return f"removed, {removed} passages"

        return self._start("remove", name, work)

    def start_reset(
        self, then: Callable[[], int], done: Callable[[int, int], None] | None = None
    ) -> bool:
        """Remove every passage in the background, then run `then`, then `done`.

        Args:
            then: Deletes the files and empties the manifest; returns how many files.
            done: Called with the numbers of documents and passages removed, on success only.

        Returns:
            False if another job is running, in which case nothing starts.
        """

        def work() -> str:
            passages = purge(self._collection)
            documents = then()
            if done is not None:
                done(documents, passages)
            return f"removed {documents} documents, {passages} passages"

        return self._start("reset", "all documents", work)

    def run_now(self, action: str, name: str, work: Callable[[], str]) -> JobStatus:
        """Run a job in the calling thread and return its final status; used by tests."""
        self._finish(self._begin(action, name), work)
        return self.status()

    def _index(self, name: str, tags: dict[str, list[str]]) -> str:
        root = self._settings.indexing.documents_path.resolve()
        document = check_entry({"file": name, "tags": tags}, root, self._attributes)
        if isinstance(document, HeldBack):
            removed = remove_document(self._collection, name)
            return f"held back, {document.reason} ({removed} old passages removed)"
        return index_document(
            self._collection, self._embedder, self._settings, document, self._attributes
        )

    def _start(self, action: str, name: str, work: Callable[[], str]) -> bool:
        with self._lock:
            if self._status.state == "running":
                return False
            status = self._status = JobStatus("running", action, name, datetime.now(UTC))
        threading.Thread(target=self._finish, args=(status, work), daemon=True).start()
        return True

    def _begin(self, action: str, name: str) -> JobStatus:
        status = JobStatus("running", action, name, datetime.now(UTC))
        with self._lock:
            self._status = status
        return status

    def _finish(self, status: JobStatus, work: Callable[[], str]) -> None:
        try:
            final = replace(status, state="finished", outcome=work())
        except Exception as error:
            logger.exception("%s of %s failed", status.action, status.document)
            final = replace(status, state="failed", outcome=str(error) or type(error).__name__)
        with self._lock:
            self._status = replace(final, finished_at=datetime.now(UTC))
