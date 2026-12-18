"""Uploaded documents and their tags: files in the uploads folder, tags in the manifest."""

import json
import os
import re
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from auth import InvalidTags, check_tags
from auth.grants import Attributes

from scope.indexing import READABLE
from scope.settings import Settings

# A bare file name: no folders, no leading dot.
FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]*$")


class CatalogueError(Exception):
    """Raised when the catalogue refuses a request; the message is safe to show the admin."""


class DocumentNotFound(CatalogueError):
    """Raised when no uploaded document has the given name."""

    pass


class DocumentExists(CatalogueError):
    """Raised when uploading a name that exists without asking to replace it."""

    pass


@dataclass(frozen=True)
class Entry:
    """One uploaded document as listed: its stored name, tags and file size in bytes.

    `problem` says why stored tags cannot be used, such as tags in an older format; such a
    document lists no combinations, so nobody reads it.
    """

    name: str
    tags: list[dict[str, str]]
    size_bytes: int
    problem: str = ""


class DocumentCatalogue:
    """The uploaded files and the manifest of their tags, kept consistent under one lock."""

    def __init__(self, settings: Settings, attributes: Attributes) -> None:
        """Create the catalogue.

        Args:
            settings: The indexing and admin settings.
            attributes: The document attributes tags are checked against.
        """
        self._documents_root = settings.indexing.documents_path.resolve()
        self._uploads = settings.uploads_path.resolve()
        self._folder = settings.admin.uploads_folder
        self._manifest = settings.admin_manifest_path
        self._attributes = attributes
        self._max_bytes = settings.admin.max_upload_megabytes * 1024 * 1024
        # One process serves the API, so a process lock is enough to keep the manifest consistent.
        self._lock = threading.Lock()

    def check_tags(self, raw: Any) -> list[dict[str, str]]:
        """Validate proposed tags and return them in canonical form.

        Args:
            raw: Tags as sent: a list of combinations, each mapping every field to one value.

        Returns:
            The combinations, fields in definition order, sorted.

        Raises:
            CatalogueError: The tags are not a valid list of combinations; every problem is named.
        """
        try:
            return check_tags(raw, self._attributes)
        except InvalidTags as error:
            raise CatalogueError(str(error)) from error

    def name_for(self, file_name: str) -> str:
        """Turn an uploaded file name into the stored document name.

        Args:
            file_name: The name the browser sent.

        Returns:
            The name under the uploads folder.

        Raises:
            CatalogueError: The name has folders, odd characters or an unreadable extension.
        """
        bare = Path(file_name.replace("\\", "/")).name.strip()
        if not bare or bare != file_name.strip() or not FILE_NAME.fullmatch(bare):
            raise CatalogueError(f"{file_name!r} is not an acceptable file name")
        if Path(bare).suffix.lower() not in READABLE:
            raise CatalogueError(
                f"{Path(bare).suffix or 'no extension'} cannot be read; use {', '.join(READABLE)}"
            )
        return f"{self._folder}/{bare}"

    def list(self) -> list[Entry]:
        """Every uploaded document; raises CatalogueError if the manifest is unreadable."""
        with self._lock:
            return [self._entry(raw) for raw in self._read()]

    def get(self, name: str) -> Entry:
        """One uploaded document.

        Raises:
            DocumentNotFound: No document has this name.
            CatalogueError: The manifest is unreadable.
        """
        with self._lock:
            return self._entry(self._find(self._read(), name))

    def add(self, file_name: str, content: bytes, tags: Any, replace: bool = False) -> Entry:
        """Store an uploaded file and its tags.

        Args:
            file_name: The name the browser sent.
            content: The file's bytes.
            tags: The proposed tags.
            replace: Whether an existing document of the same name may be overwritten.

        Returns:
            The stored entry.

        Raises:
            DocumentExists: The name exists and replace is False.
            CatalogueError: The name, tags or content are not acceptable.
        """
        name = self.name_for(file_name)
        checked = self.check_tags(tags)
        if not content:
            raise CatalogueError(f"{file_name} is empty")
        if len(content) > self._max_bytes:
            raise CatalogueError(f"{file_name} is larger than the upload limit")
        with self._lock:
            entries = self._read()
            if any(raw["file"] == name for raw in entries) and not replace:
                raise DocumentExists(f"{name} already exists")
            self._uploads.mkdir(parents=True, exist_ok=True)
            _write_atomically(self._uploads / Path(name).name, content)
            entries = [raw for raw in entries if raw["file"] != name] + [
                {"file": name, "tags": checked}
            ]
            self._write(entries)
            return Entry(name, checked, len(content))

    def retag(self, name: str, tags: Any) -> Entry:
        """Replace a document's tags in the manifest; its passages are re-indexed separately.

        Raises:
            DocumentNotFound: No document has this name.
            CatalogueError: The tags are not acceptable.
        """
        checked = self.check_tags(tags)
        with self._lock:
            entries = self._read()
            self._find(entries, name)
            self._write(
                [{"file": name, "tags": checked} if raw["file"] == name else raw for raw in entries]
            )
            return self._entry({"file": name, "tags": checked})

    def remove(self, name: str) -> None:
        """Delete a document's file and manifest entry; remove its passages from the store first.

        Raises:
            DocumentNotFound: No document has this name.
        """
        with self._lock:
            entries = self._read()
            self._find(entries, name)
            self._path(name).unlink(missing_ok=True)
            self._write([raw for raw in entries if raw["file"] != name])

    def clear(self) -> int:
        """Delete every uploaded file and empty the manifest; remove the passages first.

        Returns:
            How many files were deleted.
        """
        with self._lock:
            files = [path for path in self._uploads.glob("*") if path.is_file()]
            for path in files:
                path.unlink()
            self._write([])
            return len(files)

    def _path(self, name: str) -> Path:
        path = (self._documents_root / name).resolve()
        if path.parent != self._uploads:
            raise CatalogueError(f"{name} is not an uploaded document")
        return path

    def _entry(self, raw: dict) -> Entry:
        path = self._path(raw["file"])
        size = path.stat().st_size if path.is_file() else 0
        try:
            return Entry(raw["file"], check_tags(raw.get("tags"), self._attributes), size)
        except InvalidTags as error:
            return Entry(raw["file"], [], size, str(error))

    @staticmethod
    def _find(entries: list[dict], name: str) -> dict:
        for raw in entries:
            if raw["file"] == name:
                return raw
        raise DocumentNotFound(f"{name} is not an uploaded document")

    def _read(self) -> list[dict]:
        if not self._manifest.exists():
            return []
        try:
            entries = json.loads(self._manifest.read_text(encoding="utf-8"))["documents"]
        except (ValueError, KeyError, TypeError) as error:
            # Never overwrite a manifest we cannot read: that would untag every document in it.
            raise CatalogueError(
                f"{self._manifest.name} is not readable; fix it by hand"
            ) from error
        return [raw for raw in entries if isinstance(raw, dict) and raw.get("file")]

    def _write(self, entries: list[dict]) -> None:
        self._manifest.parent.mkdir(parents=True, exist_ok=True)
        ordered = sorted(entries, key=lambda raw: raw["file"])
        _write_atomically(
            self._manifest, (json.dumps({"documents": ordered}, indent=2) + "\n").encode()
        )


def _write_atomically(target: Path, content: bytes) -> None:
    """Readers see the old file or the new one, never half of either."""
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(content)
        os.replace(temporary, target)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
