"""Load tagged documents from a manifest into the vector store.

Run as `python -m scope.indexing MANIFEST` to re-index every entry, or with `--rebuild` to purge
every passage first. Neither touches the source files or the manifest.
"""

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Any

import chromadb
from auth import AuthorizationLayer, EntitlementLookupFailed, InvalidTags, check_tags
from auth.grants import Attributes
from auth.store_filter import document_metadata
from docx import Document as WordDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

from scope.retrieval import Embedder, EmbeddingFailed
from scope.settings import ConfigurationError, Settings, load_settings

READABLE = (".pdf", ".docx", ".eml", ".txt", ".md")
# Passages deleted per call when the whole store is purged.
PURGE_BATCH = 1000


class IndexingError(Exception):
    """Raised when an indexing run cannot continue."""


class UnreadableDocument(Exception):
    """Raised when one file cannot be parsed; it is held back and the run continues."""


@dataclass(frozen=True)
class Document:
    """A manifest entry whose file and tags passed every check."""

    name: str
    path: Path
    tags: list[dict[str, str]]

    def metadata(self, attributes: Attributes) -> dict[str, bool | str]:
        """The metadata every passage of this document is stored with.

        Args:
            attributes: The document attributes, from the definition role.

        Returns:
            The combination flags in the layout the layer's store filter reads.
        """
        return document_metadata(self.tags, attributes)


@dataclass(frozen=True)
class HeldBack:
    """A manifest entry that is not indexed, and why."""

    name: str | None
    reason: str


def check_entry(entry: Any, documents_root: Path, attributes: Attributes) -> Document | HeldBack:
    """Check a manifest entry. It becomes a Document only if its file and tags are valid.

    Args:
        entry: One raw manifest entry.
        documents_root: The folder every file must resolve inside.
        attributes: The document attributes, from the definition role.

    Returns:
        The document, or why it is held back.
    """
    if not isinstance(entry, dict) or not entry.get("file"):
        return HeldBack(None, "entry has no 'file'")
    name = str(entry["file"])
    path = (documents_root / name).resolve()
    if documents_root not in path.parents:
        return HeldBack(name, "resolves outside the documents folder")
    if not path.is_file():
        return HeldBack(name, "no such file")
    if path.suffix.lower() not in READABLE:
        return HeldBack(
            name, f"{path.suffix or 'no extension'} is not one of {', '.join(READABLE)}"
        )

    try:
        tags = check_tags(entry.get("tags"), attributes)
    except InvalidTags as error:
        return HeldBack(name, str(error))
    return Document(name, path, tags)


def read_text(path: Path) -> str:
    """Extract a document's plain text.

    Args:
        path: A PDF, Word, email or plain text file.

    Returns:
        The text; empty for a scanned PDF without a text layer.

    Raises:
        UnreadableDocument: The file cannot be parsed.
    """
    readers = {".pdf": _pdf_text, ".docx": _docx_text, ".eml": _email_text}
    reader = readers.get(path.suffix.lower())
    try:
        return reader(path) if reader else path.read_text(encoding="utf-8", errors="replace")
    except Exception as error:
        raise UnreadableDocument(f"{path.name} could not be read: {error}") from error


def _pdf_text(path: Path) -> str:
    return "\n\n".join(page.extract_text() or "" for page in PdfReader(path).pages)


def _docx_text(path: Path) -> str:
    """Body paragraphs and table rows in document order; headers and footers are left out."""
    document = WordDocument(str(path))
    parts = []
    for child in document.element.body.iterchildren():
        if child.tag.endswith("}p"):
            parts.append(Paragraph(child, document).text)
        elif child.tag.endswith("}tbl"):
            parts += [
                " | ".join(cell.text for cell in row.cells) for row in Table(child, document).rows
            ]
    return "\n\n".join(part for part in parts if part.strip())


def _email_text(path: Path) -> str:
    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    headers = [
        f"{name}: {message[name]}" for name in ("Subject", "From", "To", "Date") if message[name]
    ]
    body = message.get_body(preferencelist=("plain",))
    return "\n".join(headers) + "\n\n" + (body.get_content() if body else "")


def split_into_passages(text: str, size: int, overlap: int) -> list[str]:
    """Split text into overlapping passages, preferring paragraph or sentence breaks.

    Args:
        text: The document's text.
        size: The most characters in one passage.
        overlap: How many characters consecutive passages share.

    Returns:
        The non-blank passages in order.
    """
    text = text.strip()
    passages, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            window = text[start:end]
            boundary = max(window.rfind("\n\n"), window.rfind(". "))
            # Ignore early boundaries, which would make tiny passages.
            if boundary > size // 2:
                end = start + boundary + 1
        if passage := text[start:end].strip():
            passages.append(passage)
        if end >= len(text):
            break
        start = max(end - overlap, start + size - overlap)
    return passages


def passage_id(document_name: str, position: int) -> str:
    """A stable id from the document name and the passage's position in it."""
    return f"{hashlib.sha256(document_name.encode()).hexdigest()[:12]}-{position:04d}"


def open_collection(settings: Settings) -> Any:
    """Open the configured collection with cosine distance, creating it if needed."""
    settings.vector_store.path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(settings.vector_store.path))
    return client.get_or_create_collection(
        settings.vector_store.collection_name, metadata={"hnsw:space": "cosine"}
    )


def remove_document(collection: Any, name: str) -> int:
    """Delete every passage of a document.

    Args:
        collection: The Chroma collection.
        name: The document name as stored.

    Returns:
        How many passages were deleted.
    """
    held = collection.get(where={"document_name": name}, include=[])["ids"]
    if held:
        collection.delete(ids=held)
    return len(held)


def purge(collection: Any) -> int:
    """Delete every passage in the collection, in batches; the collection itself is kept.

    Args:
        collection: The Chroma collection.

    Returns:
        How many passages were deleted.
    """
    ids = collection.get(include=[])["ids"]
    for start in range(0, len(ids), PURGE_BATCH):
        collection.delete(ids=ids[start : start + PURGE_BATCH])
    return len(ids)


def index_document(
    collection: Any,
    embedder: Embedder,
    settings: Settings,
    document: Document,
    attributes: Attributes,
) -> str:
    """Write one document's passages, replacing any old ones.

    Args:
        collection: The Chroma collection.
        embedder: The embedding client.
        settings: The application settings.
        document: The checked document.
        attributes: The document attributes, from the definition role.

    Returns:
        What happened: indexed, unchanged, or held back with the reason.

    Raises:
        IndexingError: Embedding failed; the old passages are left in place.
    """
    try:
        text = read_text(document.path)
    except UnreadableDocument as error:
        removed = remove_document(collection, document.name)
        return f"held back, {error} ({removed} old passages removed)"
    fingerprint = hashlib.sha256(
        json.dumps([text, document.tags, attributes.names], sort_keys=True).encode()
    ).hexdigest()[:24]

    current = collection.get(where={"document_name": document.name}, include=["metadatas"], limit=1)
    if current["metadatas"] and current["metadatas"][0].get("fingerprint") == fingerprint:
        return "unchanged"

    config = settings.indexing
    passages = split_into_passages(text, config.chunk_size, config.chunk_overlap)
    if not passages:
        removed = remove_document(collection, document.name)
        return f"held back, no readable text ({removed} old passages removed)"

    # Embed before deleting, so an Ollama failure leaves the old passages in place.
    try:
        vectors = embedder.embed(passages)
    except EmbeddingFailed as error:
        raise IndexingError(str(error)) from error

    # Delete everything first: a shorter new version would otherwise leave old tail passages.
    remove_document(collection, document.name)
    metadata = {
        "document_name": document.name,
        "fingerprint": fingerprint,
        **document.metadata(attributes),
    }
    collection.add(
        ids=[passage_id(document.name, n) for n in range(len(passages))],
        documents=passages,
        embeddings=vectors,
        metadatas=[{**metadata, "position": n} for n in range(len(passages))],
    )
    return f"indexed, {len(passages)} passages"


def index_manifest(
    settings: Settings,
    attributes: Attributes,
    manifest: Path,
    collection: Any,
    embedder: Embedder,
) -> list[str]:
    """Index every manifest entry; held-back entries lose their old passages.

    Removing them means stale tags grant nothing.

    Args:
        settings: The application settings.
        attributes: The document attributes, from the definition role.
        manifest: The manifest file.
        collection: The Chroma collection.
        embedder: The embedding client.

    Returns:
        One report line per entry.

    Raises:
        IndexingError: The manifest is unreadable or embedding failed.
    """
    try:
        entries = json.loads(manifest.read_text(encoding="utf-8"))["documents"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise IndexingError(
            f"{manifest} is not a manifest with a 'documents' list: {error}"
        ) from error

    root = settings.indexing.documents_path.resolve()
    report = []
    for entry in entries:
        result = check_entry(entry, root, attributes)
        if isinstance(result, HeldBack):
            removed = remove_document(collection, result.name) if result.name else 0
            report.append(
                f"held back  {result.name}: {result.reason} ({removed} old passages removed)"
            )
        else:
            report.append(
                f"{result.name}: "
                f"{index_document(collection, embedder, settings, result, attributes)}"
            )
    return report


def main(argv: list[str] | None = None) -> int:
    """Re-index every document in a manifest, for example after changing the embedding model.

    Args:
        argv: Command-line arguments; sys.argv when None.

    Returns:
        The process exit code.
    """
    parser = argparse.ArgumentParser(prog="scope.indexing", description=__doc__.splitlines()[0])
    parser.add_argument("manifest", type=Path)
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="delete every passage first; source files and the manifest are kept",
    )
    arguments = parser.parse_args(argv)
    try:
        settings = load_settings()
        # The attribute definition lives in Keycloak; the layer reads it once and is closed.
        layer = AuthorizationLayer.from_keycloak(
            settings.keycloak_config(),
            settings.entitlements.token_lifetime_seconds,
            settings.entitlements.cache_max_users,
        )
        attributes = layer.attributes
        layer.close()
        collection = open_collection(settings)
        embedder = Embedder.from_settings(settings)
        if arguments.rebuild:
            print(f"purged {purge(collection)} passages")
        for line in index_manifest(
            settings, attributes, arguments.manifest.resolve(), collection, embedder
        ):
            print(line)
    except (ConfigurationError, EntitlementLookupFailed, IndexingError) as error:
        print(f"indexing stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
