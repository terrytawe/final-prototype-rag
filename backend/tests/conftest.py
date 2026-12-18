"""Shared builders: grants and tokens, a realm-shaped layer without HTTP, and a test .env."""

from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path

import chromadb
import pytest
from auth import Attributes, AuthorizationLayer, EntitlementLookupFailed, Grant, ScopeToken
from auth.audit import DecisionLog
from auth.entitlements import KeycloakRole, KeycloakUser
from auth.grants import Definition
from auth.identity import InvalidToken

# Every field is required: documents are tagged with complete combinations of both.
ATTRIBUTES = Attributes(
    names=("country", "sector"),
    required=("country", "sector"),
    allowed={"country": ("KE", "TZ"), "sector": ("ENERGY", "TRANSPORT")},
)

# The realm's definition role, as the layer reads it.
DEFINITION = Definition(
    Attributes(
        names=("area", "level"),
        required=("area", "level"),
        allowed={"area": ("hr", "it", "finance", "operations"), "level": ("1", "2", "3")},
    ),
    ("display", "create", "change", "delete"),
)


def _role(area: str, level: str, activity: str = "display") -> dict[str, list[str]]:
    return {"object": ["document"], "area": [area], "level": [level], "activity": [activity]}


# Effective authorization roles per user, as Keycloak resolves the realm's groups.
ROLES = {
    "hr_documents_reader.authorization_1": _role("hr", "1,2"),
    "it_documents_reader.authorization_1": _role("it", "1"),
    "it_documents_engineer.authorization_1": _role("it", "1,2"),
    "finance_documents_reader.authorization_1": _role("finance", "1,2,3"),
    "hr_documents_manager.authorization_1": _role("hr", "1,2,3"),
    "hr_documents_manager.authorization_2": _role("hr", "1,2", "create, change"),
    "document_administrator.authorization_1": _role("*", "*", "display,create,change,delete"),
}
HOLDINGS = {
    "administrator": ["document_administrator.authorization_1"],
    "bob": ["it_documents_engineer.authorization_1"],
    "diana": ["hr_documents_manager.authorization_1", "hr_documents_manager.authorization_2"],
    "james": ["document_administrator.authorization_1"],
    "john": ["hr_documents_reader.authorization_1", "it_documents_reader.authorization_1"],
    "mary": ["finance_documents_reader.authorization_1"],
    "terry": [],
    "tiffany": [
        "finance_documents_reader.authorization_1",
        "it_documents_engineer.authorization_1",
    ],
}

ENV = {
    "LOG_LEVEL": "info",
    "KEYCLOAK_URL": "http://keycloak.test",
    "KEYCLOAK_REALM": "project",
    "KEYCLOAK_CLIENT_ID": "project",
    "ENTITLEMENTS_CLIENT_ID": "project-entitlements",
    "ENTITLEMENTS_CLIENT_SECRET": "test-secret",
    "SCOPE_TOKEN_LIFETIME_SECONDS": "60",
    "SCOPE_TOKEN_CACHE_MAX_USERS": "10",
    "AUDIT_PATH": "logs/decisions.jsonl",
    "CHROMA_PATH": "store",
    "CHROMA_COLLECTION": "docs",
    "OLLAMA_URL": "http://ollama",
    "EMBEDDING_MODEL": "model",
    "EMBEDDING_TIMEOUT_SECONDS": "1",
    "ANSWER_PROVIDER": "ollama",
    "ANSWER_MODEL": "model",
    "MAX_TOKENS": "100",
    "PASSAGES_SENT": "5",
    "CHUNK_SIZE": "200",
    "CHUNK_OVERLAP": "20",
    "DOCUMENTS_PATH": "documents",
    "UPLOADS_FOLDER": "uploads",
    "MANIFEST": "manifests/admin-uploads.json",
    "MAX_UPLOAD_MEGABYTES": "1",
}

_collection_names = count()


def write_env(root: Path, **overrides: str) -> Path:
    """Write a complete .env into `root`, with any values replaced."""
    values = ENV | overrides
    (root / ".env").write_text("".join(f"{key}={value}\n" for key, value in values.items()))
    return root


def subject(username: str) -> str:
    return f"id-{username}"


def bearer(username: str) -> dict[str, str]:
    """The Authorization header FakeVerifier accepts for a user."""
    return {"Authorization": f"Bearer token-{username}"}


class FakeEntitlements:
    """Keycloak's answers for the realm's users and roles, held in memory."""

    def __init__(self) -> None:
        self.holdings = {user: list(roles) for user, roles in HOLDINGS.items()}
        self.down = False

    def _available(self) -> None:
        if self.down:
            raise EntitlementLookupFailed("Keycloak is down")

    def user(self, user_id: str) -> KeycloakUser | None:
        self._available()
        name = user_id.removeprefix("id-")
        return KeycloakUser(user_id, name, True) if name in self.holdings else None

    def subject_of(self, username: str) -> str | None:
        self._available()
        name = username.strip().lower()
        return subject(name) if name in self.holdings else None

    def users(self) -> list[KeycloakUser]:
        self._available()
        return [KeycloakUser(subject(name), name, True) for name in sorted(self.holdings)]

    def roles_of(self, user_id: str) -> list[KeycloakRole]:
        self._available()
        names = self.holdings.get(user_id.removeprefix("id-"), [])
        return [KeycloakRole(name, attributes=ROLES[name]) for name in names]

    def roles(self) -> list[KeycloakRole]:
        self._available()
        return [KeycloakRole(name, attributes=attributes) for name, attributes in ROLES.items()]

    def check_reachable(self) -> None:
        self._available()

    def close(self) -> None:
        pass


class FakeVerifier:
    """Accepts "token-<username>" and nothing else; it can also fail to fetch keys."""

    def subject(self, access_token: str) -> str:
        if not access_token.startswith("token-"):
            raise InvalidToken("not signed by the realm")
        return subject(access_token.removeprefix("token-"))

    def close(self) -> None:
        pass


def realm_layer(log_path: Path | None = None) -> tuple[AuthorizationLayer, FakeEntitlements]:
    """A layer over the realm's users and roles, with its fake Keycloak."""
    entitlements = FakeEntitlements()
    layer = AuthorizationLayer(
        entitlements, FakeVerifier(), DEFINITION, 60, 10, DecisionLog(log_path)
    )
    return layer, entitlements


def grant(actions: str = "display", **conditions: str | list[str]) -> Grant:
    return Grant(
        conditions={
            name: [value] if isinstance(value, str) else value for name, value in conditions.items()
        },
        actions=actions.split(),
    )


def token(*grants: Grant) -> ScopeToken:
    now = datetime.now(UTC)
    return ScopeToken(
        user_id="PERSON", grants=list(grants), issued_at=now, expires_at=now + timedelta(minutes=5)
    )


@pytest.fixture
def collection():
    client = chromadb.EphemeralClient()
    return client.create_collection(
        f"test-{next(_collection_names)}", metadata={"hnsw:space": "cosine"}
    )
