"""ChromaDB enforcement: how combinations are stored, and a scope token as a `where` filter."""

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from auth.grants import (
    Attributes,
    Combination,
    InvalidTags,
    Tags,
    all_combinations,
    check_tags,
    combinations_of,
    grant_combinations,
    grant_problem,
    to_dicts,
)
from auth.scope_token import ScopeToken

logger = logging.getLogger(__name__)

# Stored keys and the filter live in one module so they cannot drift apart. Only plain dicts are
# built, so the layer never imports chromadb.
ACCESS_PREFIX = "access_"
# Chroma metadata holds scalars only, so the combinations are kept as one JSON string as well.
COMBINATIONS_KEY = "access_combinations"


@dataclass(frozen=True)
class FilterOutcome:
    """What a token compiled to. "nothing" must never reach the store."""

    kind: Literal["nothing", "everything", "restricted"]
    where: dict[str, Any] | None = None


def _escape(value: str) -> str:
    return value.replace("%", "%25").replace("_", "%5F")


def combination_key(combination: Combination) -> str:
    """The store key flagging one complete combination, such as `access_it_2`.

    Values are escaped, so "_" inside a value can never make two combinations share a key.

    Args:
        combination: The values in definition field order.

    Returns:
        The metadata key.
    """
    return ACCESS_PREFIX + "_".join(_escape(value) for value in combination)


def document_metadata(tags: Tags, attributes: Attributes) -> dict[str, bool | str]:
    """Build the metadata a passage is stored with.

    Args:
        tags: The document's checked tags.
        attributes: The document attributes.

    Returns:
        One true flag per combination, plus the combinations as a JSON string. Combinations
        the document does not carry get no key: Chroma never matches a missing key.
    """
    held = combinations_of(tags, attributes)
    metadata: dict[str, bool | str] = {combination_key(c): True for c in held}
    metadata[COMBINATIONS_KEY] = json.dumps(to_dicts(held, attributes))
    return metadata


def combinations_from_metadata(
    metadata: Mapping[str, Any], attributes: Attributes
) -> list[dict[str, str]]:
    """Read a stored record's combinations back, or none when they cannot be trusted.

    The flags are what the filter matched, and the JSON is what people read, so a record whose
    two disagree, or whose combinations no longer fit the definition, carries none.

    Args:
        metadata: The record's metadata as stored.
        attributes: The document attributes.

    Returns:
        The combinations in canonical form, or an empty list.
    """
    raw = metadata.get(COMBINATIONS_KEY)
    if not isinstance(raw, str):
        return []
    try:
        tags = check_tags(json.loads(raw), attributes)
    except ValueError, InvalidTags:
        return []
    expected = {combination_key(c) for c in combinations_of(tags, attributes)}
    flagged = {
        key
        for key, flag in metadata.items()
        if key.startswith(ACCESS_PREFIX) and key != COMBINATIONS_KEY and flag is True
    }
    if flagged != expected:
        name = metadata.get("document_name")
        logger.warning("stored flags and combinations disagree for %s", name)
        return []
    return tags


def build_filter(token: ScopeToken, attributes: Attributes) -> FilterOutcome:
    """Compile a scope token into a Chroma `where` filter that admits exactly what `reaches` does.

    Each usable display grant is expanded into the complete combinations it covers, and each
    combination is one stored flag, so values are never pooled across grants or combinations.
    Unusable grants are skipped, never widened.

    Args:
        token: The person's scope token.
        attributes: The document attributes.

    Returns:
        "nothing" when no grant allows display, "everything" when one grant covers every
        defined combination, otherwise "restricted" with an $or of combination flags.
    """
    every = all_combinations(attributes)
    keys: set[str] = set()
    for grant in token.grants:
        if "display" not in grant.actions:
            continue
        if problem := grant_problem(grant, attributes):
            logger.warning("ignoring grant %s: %s", grant.provenance, problem)
            continue
        covered = grant_combinations(grant, attributes)
        if every and covered == every:
            return FilterOutcome("everything")
        keys |= {combination_key(c) for c in covered}

    if not keys:
        return FilterOutcome("nothing")
    flags = [{key: {"$eq": True}} for key in sorted(keys)]
    return FilterOutcome("restricted", _combine("$or", flags))


def _combine(operator: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    # Chroma rejects $and / $or with fewer than two children.
    return items[0] if len(items) == 1 else {operator: items}
