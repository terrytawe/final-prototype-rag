"""An in-memory Keycloak realm shaped like keycloak/project-realm.json, over MockTransport."""

import base64
import json
import time
from collections import Counter
from typing import Any
from urllib.parse import unquote

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from auth import AuthorizationLayer, KeycloakConfig

BASE_URL = "http://keycloak.test"
CONFIG = KeycloakConfig(
    url=BASE_URL,
    realm="project",
    client_id="project",
    entitlements_client_id="project-entitlements",
    entitlements_client_secret="test-secret",
)
REALM_URL = f"{BASE_URL}/realms/project"
ADMIN_URL = f"{BASE_URL}/admin/realms/project"
CLIENT_UUID = "uuid-project"
SERVICE_TOKEN = "service-token"

DEFINITION = {
    "area": ["hr, it, finance, operations"],
    "activity": ["display, create, change, delete"],
    "fields": ["area, level"],
    "level": ["1,2,3"],
    "required": ["area, level"],
}


def _grant(area: str, level: str, activity: str = "display") -> dict[str, list[str]]:
    return {"area": [area], "level": [level], "activity": [activity], "object": ["document"]}


# Role name -> attributes; composites carry none, as in the export.
ROLES: dict[str, dict[str, list[str]]] = {
    "authorization_object.document": DEFINITION,
    "hr_documents_reader.authorization_1": _grant("hr", "1,2"),
    "it_documents_reader.authorization_1": _grant("it", "1"),
    "it_documents_engineer.authorization_1": _grant("it", "1,2"),
    "finance_documents_reader.authorization_1": _grant("finance", "1,2,3"),
    "hr_documents_manager.authorization_1": _grant("hr", "1,2,3"),
    "hr_documents_manager.authorization_2": _grant("hr", "1,2", "create, change"),
    "document_administrator.authorization_1": _grant("*", "*", "display,create,change,delete"),
    "hr_documents_reader": {},
    "it_documents_reader": {},
    "it_documents_engineer": {},
    "finance_documents_reader": {},
    "hr_documents_manager": {},
    "document_administrator": {},
}
COMPOSITES = {
    name: [f"{name}.authorization_1"]
    + ([f"{name}.authorization_2"] if name == "hr_documents_manager" else [])
    for name in ROLES
    if not ROLES[name] and name != "authorization_object.document"
}
GROUPS = {
    "document_administrator": ["document_administrator"],
    "finance_analyst": ["finance_documents_reader"],
    "hr_benefits_officer": ["hr_documents_reader", "it_documents_reader"],
    "hr_manager": ["hr_documents_manager"],
    "it_engineer": ["it_documents_engineer"],
}
MEMBERSHIPS = {
    "administrator": ["document_administrator"],
    "bob": ["it_engineer"],
    "diana": ["hr_manager"],
    "james": ["document_administrator"],
    "john": ["hr_benefits_officer"],
    "mary": ["finance_analyst"],
    "terry": [],
    "tiffany": ["finance_analyst", "it_engineer"],
}


def subject(username: str) -> str:
    """The fake user id of a username."""
    return f"id-{username}"


class FakeKeycloak:
    """Answers the token, JWKS and Admin API endpoints the layer calls; counts every call."""

    def __init__(self) -> None:
        self.roles = {name: dict(attributes) for name, attributes in ROLES.items()}
        self.memberships = {user: list(groups) for user, groups in MEMBERSHIPS.items()}
        self.disabled: set[str] = set()
        self.down = False
        self.admin_status: int | None = None
        self.calls: Counter[str] = Counter()
        self.requests: list[httpx.Request] = []
        self.rotate_key()

    def rotate_key(self) -> None:
        """Replace the realm's signing key with a new one under a new key id."""
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = f"key-{time.monotonic_ns()}"

    def transport(self) -> httpx.MockTransport:
        """The transport to give an httpx client."""
        return httpx.MockTransport(self.handle)

    def client(self) -> httpx.Client:
        """An httpx client that talks to this realm."""
        return httpx.Client(transport=self.transport())

    def layer(self, audit_path=None, lifetime_seconds: int = 60) -> AuthorizationLayer:
        """A layer built exactly as the backend builds it, against this realm."""
        return AuthorizationLayer.from_keycloak(
            CONFIG, lifetime_seconds, 10, audit_path, client=self.client()
        )

    def access_token(self, username: str, key=None, kid: str | None = None, **claims) -> str:
        """A signed access token for a user, as the project client receives it."""
        now = int(time.time())
        body = {
            "iss": REALM_URL,
            "aud": ["project", "account"],
            "azp": "project",
            "typ": "Bearer",
            "sub": subject(username),
            "preferred_username": username,
            "iat": now,
            "exp": now + 300,
        } | claims
        return jwt.encode(
            {k: v for k, v in body.items() if v is not None},
            key or self.key,
            algorithm="RS256",
            headers={"kid": kid or self.kid},
        )

    def effective_roles(self, username: str) -> list[str]:
        """The user's effective client roles: the group composites and what they contain."""
        names: list[str] = []
        for group in self.memberships.get(username, []):
            for composite in GROUPS[group]:
                for name in [composite, *COMPOSITES.get(composite, [])]:
                    if name not in names:
                        names.append(name)
        return names

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("connection refused", request=request)
        path = unquote(request.url.path)
        if path == "/realms/project/protocol/openid-connect/token":
            self.calls["token"] += 1
            return self._service_token(request)
        if path == "/realms/project/protocol/openid-connect/certs":
            self.calls["certs"] += 1
            return httpx.Response(200, json=self.jwks())
        if path.startswith("/admin/realms/project/"):
            self.calls["admin"] += 1
            if request.headers.get("Authorization") != f"Bearer {SERVICE_TOKEN}":
                return httpx.Response(401, json={"error": "HTTP 401 Unauthorized"})
            if self.admin_status is not None:
                return httpx.Response(self.admin_status, json={"error": "refused"})
            return self._admin(path.removeprefix("/admin/realms/project"), request.url.params)
        return httpx.Response(404)

    def jwks(self) -> dict[str, Any]:
        public = json.loads(RSAAlgorithm.to_jwk(self.key.public_key()))
        return {"keys": [public | {"kid": self.kid, "use": "sig", "alg": "RS256"}]}

    def _service_token(self, request: httpx.Request) -> httpx.Response:
        expected = "Basic " + base64.b64encode(b"project-entitlements:test-secret").decode()
        if request.headers.get("Authorization") != expected:
            return httpx.Response(401, json={"error": "unauthorized_client"})
        return httpx.Response(200, json={"access_token": SERVICE_TOKEN, "expires_in": 300})

    def _admin(self, path: str, params) -> httpx.Response:
        brief = params.get("briefRepresentation", "true") != "false"
        parts = path.strip("/").split("/")
        if parts == ["clients"]:
            found = [{"id": CLIENT_UUID, "clientId": "project"}]
            return httpx.Response(
                200, json=[c for c in found if c["clientId"] == params.get("clientId")]
            )
        if parts == ["users"]:
            users = [self._user(name) for name in sorted(self.memberships)]
            if "username" in params:
                users = [u for u in users if u["username"] == params["username"]]
            first, size = int(params.get("first", 0)), int(params.get("max", 100))
            return httpx.Response(200, json=users[first : first + size])
        if len(parts) == 2 and parts[0] == "users":
            username = parts[1].removeprefix("id-")
            if username not in self.memberships:
                return httpx.Response(404, json={"error": "User not found"})
            return httpx.Response(200, json=self._user(username))
        if parts[:1] == ["users"] and parts[2:] == [
            "role-mappings",
            "clients",
            CLIENT_UUID,
            "composite",
        ]:
            username = parts[1].removeprefix("id-")
            names = self.effective_roles(username)
            return httpx.Response(200, json=[self._role(name, brief) for name in names])
        if parts == ["clients", CLIENT_UUID, "roles"]:
            roles = [self._role(name, brief) for name in sorted(self.roles)]
            first, size = int(params.get("first", 0)), int(params.get("max", 100))
            return httpx.Response(200, json=roles[first : first + size])
        if parts[:3] == ["clients", CLIENT_UUID, "roles"] and len(parts) == 4:
            if parts[3] not in self.roles:
                return httpx.Response(404, json={"error": "Could not find role"})
            return httpx.Response(200, json=self._role(parts[3], brief=False))
        return httpx.Response(404, json={"error": "unknown path"})

    def _user(self, username: str) -> dict[str, Any]:
        return {
            "id": subject(username),
            "username": username,
            "enabled": username not in self.disabled,
        }

    def _role(self, name: str, brief: bool) -> dict[str, Any]:
        role: dict[str, Any] = {"id": f"role-{name}", "name": name, "description": ""}
        if not brief:
            role["attributes"] = self.roles[name]
        return role
