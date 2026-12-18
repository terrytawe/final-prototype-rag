"""What Keycloak says a person holds: their effective client roles, with attributes."""

import threading
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, SecretStr

# Keycloak answers in milliseconds locally; a lookup slower than this is treated as a failure.
TIMEOUT_SECONDS = 10.0
# The service token is renewed this long before Keycloak says it expires.
TOKEN_MARGIN_SECONDS = 30
PAGE_SIZE = 100


class EntitlementLookupFailed(Exception):
    """Raised when Keycloak cannot say what a person may do. Never to be read as "nothing"."""


class KeycloakConfig(BaseModel):
    """Where the realm is, and the clients the layer uses."""

    model_config = ConfigDict(frozen=True)

    url: str
    realm: str
    client_id: str
    entitlements_client_id: str
    entitlements_client_secret: SecretStr

    @property
    def realm_url(self) -> str:
        """The realm's base URL, which is also the issuer of its tokens."""
        return f"{self.url.rstrip('/')}/realms/{quote(self.realm, safe='')}"

    @property
    def admin_url(self) -> str:
        """The realm's Admin REST API base URL."""
        return f"{self.url.rstrip('/')}/admin/realms/{quote(self.realm, safe='')}"


@dataclass(frozen=True)
class KeycloakRole:
    """A client role as Keycloak returns it."""

    name: str
    description: str = ""
    attributes: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class KeycloakUser:
    """A realm user as Keycloak returns it."""

    id: str
    username: str
    enabled: bool


class Entitlements:
    """Reads users and client roles through the confidential service-account client."""

    def __init__(self, config: KeycloakConfig, client: httpx.Client | None = None) -> None:
        """Create a reader; nothing is fetched until it is first used.

        Args:
            config: The realm and clients.
            client: The HTTP client, replaceable in tests.
        """
        self._config = config
        self._http = client or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._lock = threading.Lock()
        self._token: str | None = None
        self._token_expires = 0.0
        self._client_uuid: str | None = None

    def user(self, subject: str) -> KeycloakUser | None:
        """Look a user up by id.

        Args:
            subject: The user's id, the `sub` of their access token.

        Returns:
            The user, or None when the realm has no such user.

        Raises:
            EntitlementLookupFailed: Keycloak cannot be read.
        """
        raw = self._get(f"/users/{quote(subject, safe='')}", missing_ok=True)
        return None if raw is None else _user(raw)

    def subject_of(self, username: str) -> str | None:
        """Find a user's id from their username.

        Args:
            username: The username, matched exactly as Keycloak stores it (lower case).

        Returns:
            The user's id, or None when nobody has that username.

        Raises:
            EntitlementLookupFailed: Keycloak cannot be read.
        """
        found = self._get(
            "/users",
            {"username": username.strip().lower(), "exact": "true", "briefRepresentation": "true"},
        )
        return found[0]["id"] if found else None

    def users(self) -> list[KeycloakUser]:
        """List every user of the realm.

        Returns:
            All users, page by page.

        Raises:
            EntitlementLookupFailed: Keycloak cannot be read.
        """
        users: list[KeycloakUser] = []
        while True:
            page = self._get(
                "/users", {"first": len(users), "max": PAGE_SIZE, "briefRepresentation": "true"}
            )
            users += [_user(raw) for raw in page]
            if len(page) < PAGE_SIZE:
                return users

    def roles_of(self, subject: str) -> list[KeycloakRole]:
        """Return a user's effective roles of the client, held directly, by group or composite.

        Args:
            subject: The user's id.

        Returns:
            Each effective client role with its attributes.

        Raises:
            EntitlementLookupFailed: Keycloak cannot be read.
        """
        path = f"/users/{quote(subject, safe='')}/role-mappings/clients/{self._uuid()}/composite"
        return [_role(raw) for raw in self._get(path, {"briefRepresentation": "false"})]

    def roles(self) -> list[KeycloakRole]:
        """Return every role of the client with its attributes.

        Raises:
            EntitlementLookupFailed: Keycloak cannot be read.
        """
        path = f"/clients/{self._uuid()}/roles"
        roles: list[KeycloakRole] = []
        while True:
            page = self._get(
                path, {"first": len(roles), "max": PAGE_SIZE, "briefRepresentation": "false"}
            )
            roles += [_role(raw) for raw in page]
            if len(page) < PAGE_SIZE:
                return roles

    def role(self, name: str) -> KeycloakRole:
        """Return one client role with its attributes.

        Args:
            name: The role name.

        Raises:
            EntitlementLookupFailed: Keycloak cannot be read, or the role does not exist.
        """
        raw = self._get(f"/clients/{self._uuid()}/roles/{quote(name, safe='')}", missing_ok=True)
        if raw is None:
            raise EntitlementLookupFailed(f"client {self._config.client_id} has no role {name}")
        return _role(raw)

    def check_reachable(self) -> None:
        """Confirm Keycloak issues the service account a token.

        Raises:
            EntitlementLookupFailed: It does not.
        """
        self._service_token()

    def close(self) -> None:
        """Close the HTTP client."""
        self._http.close()

    def _uuid(self) -> str:
        """The internal id of the client whose roles carry the grants, looked up once."""
        if self._client_uuid is None:
            found = self._get("/clients", {"clientId": self._config.client_id})
            matches = [raw for raw in found if raw.get("clientId") == self._config.client_id]
            if len(matches) != 1:
                raise EntitlementLookupFailed(f"no client {self._config.client_id} in the realm")
            self._client_uuid = matches[0]["id"]
        return self._client_uuid

    def _service_token(self) -> str:
        with self._lock:
            if self._token is not None and time.monotonic() < self._token_expires:
                return self._token
        config = self._config
        try:
            response = self._http.post(
                f"{config.realm_url}/protocol/openid-connect/token",
                data={"grant_type": "client_credentials"},
                auth=(
                    config.entitlements_client_id,
                    config.entitlements_client_secret.get_secret_value(),
                ),
            )
            response.raise_for_status()
            body = response.json()
            token, lifetime = body["access_token"], float(body["expires_in"])
        except (httpx.HTTPError, ValueError, KeyError) as error:
            raise EntitlementLookupFailed(f"no service token from Keycloak: {error}") from error
        with self._lock:
            self._token = token
            self._token_expires = time.monotonic() + max(lifetime - TOKEN_MARGIN_SECONDS, 0)
        return token

    def _get(
        self, path: str, params: dict[str, Any] | None = None, missing_ok: bool = False
    ) -> Any:
        try:
            response = self._http.get(
                f"{self._config.admin_url}{path}",
                params=params,
                headers={"Authorization": f"Bearer {self._service_token()}"},
            )
            if missing_ok and response.status_code == httpx.codes.NOT_FOUND:
                return None
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise EntitlementLookupFailed(f"Keycloak lookup {path} failed: {error}") from error


def _user(raw: Any) -> KeycloakUser:
    try:
        return KeycloakUser(str(raw["id"]), str(raw["username"]), bool(raw.get("enabled", False)))
    except (KeyError, TypeError) as error:
        raise EntitlementLookupFailed(f"unreadable user from Keycloak: {error}") from error


def _role(raw: Any) -> KeycloakRole:
    try:
        attributes = {
            str(name): [str(value) for value in values]
            for name, values in (raw.get("attributes") or {}).items()
        }
        return KeycloakRole(str(raw["name"]), str(raw.get("description") or ""), attributes)
    except (KeyError, TypeError, AttributeError) as error:
        raise EntitlementLookupFailed(f"unreadable role from Keycloak: {error}") from error
