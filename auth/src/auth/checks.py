"""Enforcement after retrieval: the result check and the citation check."""

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from auth.grants import Attributes, reaches
from auth.scope_token import ScopeToken
from auth.store_filter import combinations_from_metadata

# A bracketed citation names files ("[a.pdf, b.docx]") or passage numbers ("[1, 3]"); anything
# else in brackets, such as "[4.2m]" or "[sic]", is not a citation and is not checked.
CITATION = re.compile(r"\[([^\[\]]+)\]")
FILE_NAME = re.compile(r"[\w][\w.\- ]*\.[A-Za-z][A-Za-z0-9]{1,4}\b")
PASSAGE_NUMBER = re.compile(r"^\d{1,3}$")


def reached_by(token: ScopeToken, metadata: Mapping[str, Any], attributes: Attributes) -> list[str]:
    """Name the permissions through which the person may read a stored record.

    Args:
        token: The person's scope token.
        metadata: The record's metadata as stored.
        attributes: The document attributes.

    Returns:
        The provenance of every grant that reaches the record.
    """
    tags = combinations_from_metadata(metadata, attributes)
    return [g.provenance for g in token.grants if reaches(g, tags, attributes)]


def verify(token: ScopeToken, metadata: Mapping[str, Any], attributes: Attributes) -> bool:
    """Whether some grant lets the person read a stored record.

    Args:
        token: The person's scope token.
        metadata: The record's metadata as stored.
        attributes: The document attributes.

    Returns:
        True when at least one grant reaches the record.
    """
    tags = combinations_from_metadata(metadata, attributes)
    return any(reaches(g, tags, attributes) for g in token.grants)


def admit[T](
    token: ScopeToken,
    records: Sequence[T],
    metadata_of: Callable[[T], Mapping],
    attributes: Attributes,
) -> tuple[list[T], list[T]]:
    """Split the records a store returned into those the token reaches and those it does not.

    Args:
        token: The person's scope token.
        records: What the store returned.
        metadata_of: Gives a record's stored metadata.
        attributes: The document attributes.

    Returns:
        The records kept, and the records dropped.
    """
    kept, dropped = [], []
    for record in records:
        (kept if verify(token, metadata_of(record), attributes) else dropped).append(record)
    return kept, dropped


def cited_documents(answer: str) -> list[str]:
    """File names cited in brackets, without any folder, in order of first citation.

    Args:
        answer: The model's answer.

    Returns:
        Each cited file name once.
    """
    cited = []
    for inside in CITATION.findall(answer):
        for name in FILE_NAME.findall(inside):
            if name.strip() not in cited:
                cited.append(name.strip())
    return cited


def cited_passages(answer: str) -> list[int]:
    """Passage numbers cited in brackets, such as the 2 and 3 in "[2, 3]".

    Args:
        answer: The model's answer.

    Returns:
        Each cited passage number once.
    """
    numbers = []
    for inside in CITATION.findall(answer):
        parts = [part.strip() for part in re.split(r"[,;]", inside)]
        if all(PASSAGE_NUMBER.fullmatch(part) for part in parts):
            numbers += [int(part) for part in parts if int(part) not in numbers]
    return numbers


def unprovided_citations(answer: str, provided: Sequence[str]) -> list[str]:
    """Find citations that point outside the passages given to the model.

    Args:
        answer: The model's answer.
        provided: Each passage's document name in prompt order, so passage n is provided[n - 1].

    Returns:
        Cited file names not provided, then "passage n" for numbers out of range.
    """
    given = {_file_name(name).casefold() for name in provided}
    unknown = [name for name in cited_documents(answer) if _file_name(name).casefold() not in given]
    unknown += [f"passage {n}" for n in cited_passages(answer) if not 1 <= n <= len(provided)]
    return unknown


def _file_name(name: str) -> str:
    """Stored names carry their folder ("documents/a.pdf"); a model cites the file ("a.pdf")."""
    return name.rsplit("/", 1)[-1].strip()
