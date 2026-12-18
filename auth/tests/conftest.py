"""Shared attributes, grant and token builders, a fake realm and an in-memory collection."""

from datetime import UTC, datetime, timedelta
from itertools import count

import chromadb
import pytest
from keycloak_fake import FakeKeycloak

from auth.grants import Attributes, Grant
from auth.scope_token import ScopeToken

# Every field is required: documents are tagged with complete combinations of both.
ATTRIBUTES = Attributes(
    names=("country", "sector"),
    required=("country", "sector"),
    allowed={"country": ("KE", "TZ", "UG"), "sector": ("ENERGY", "TRANSPORT", "WATER")},
)

_collection_names = count()


def grant(actions: str = "display", **conditions: str | list[str]) -> Grant:
    return Grant(
        conditions={
            name: [value] if isinstance(value, str) else value for name, value in conditions.items()
        },
        actions=actions.split(),
    )


def tags(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    """A document's combinations from (country, sector) pairs."""
    return [{"country": country, "sector": sector} for country, sector in pairs]


def token(*grants: Grant) -> ScopeToken:
    now = datetime.now(UTC)
    return ScopeToken(
        user_id="PERSON", grants=list(grants), issued_at=now, expires_at=now + timedelta(minutes=5)
    )


@pytest.fixture
def realm():
    return FakeKeycloak()


@pytest.fixture
def collection():
    client = chromadb.EphemeralClient()
    return client.create_collection(
        f"test-{next(_collection_names)}", metadata={"hnsw:space": "cosine"}
    )
