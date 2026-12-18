"""Who is asking: an access token from the realm, verified, gives the subject."""

import threading
import time
from typing import Any

import httpx
import jwt

from auth.entitlements import TIMEOUT_SECONDS, KeycloakConfig

ALGORITHMS = ["RS256"]
# A token with an unknown key id triggers a key refetch at most this often, so forged key ids
# cannot make every request call Keycloak.
REFETCH_SECONDS = 10.0


class InvalidToken(Exception):
    """Raised when an access token is missing, malformed, forged, expired or not for this app."""


class KeysUnavailable(Exception):
    """Raised when the realm's signing keys cannot be fetched, so no token can be checked."""


class TokenVerifier:
    """Checks access tokens against the realm's published signing keys (JWKS)."""

    def __init__(self, config: KeycloakConfig, client: httpx.Client | None = None) -> None:
        """Create a verifier; the keys are fetched on first use.

        Args:
            config: The realm, and the client the tokens must be issued for.
            client: The HTTP client, replaceable in tests.
        """
        self._issuer = config.realm_url
        self._audience = config.client_id
        self._jwks_url = f"{config.realm_url}/protocol/openid-connect/certs"
        self._http = client or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._lock = threading.Lock()
        self._keys: dict[str, Any] = {}
        self._fetched_at: float | None = None

    def verify(self, access_token: str) -> dict[str, Any]:
        """Verify an access token and return its claims.

        Checks the signature, issuer, audience, expiry and that it is an access token (an ID
        token for the same client carries the same audience).

        Args:
            access_token: The encoded token from the Authorization header.

        Returns:
            The token's claims; `sub` is the user's id.

        Raises:
            InvalidToken: The token fails any check.
            KeysUnavailable: The realm's keys cannot be fetched.
        """
        try:
            header = jwt.get_unverified_header(access_token)
        except jwt.PyJWTError as error:
            raise InvalidToken(f"malformed token: {error}") from error
        if header.get("alg") not in ALGORITHMS:
            raise InvalidToken(f"unexpected algorithm {header.get('alg')!r}")
        key = self._key(str(header.get("kid", "")))
        try:
            claims = jwt.decode(
                access_token,
                key,
                algorithms=ALGORITHMS,
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as error:
            raise InvalidToken(str(error)) from error
        if claims.get("typ") != "Bearer":
            raise InvalidToken(f"not an access token: typ {claims.get('typ')!r}")
        return claims

    def subject(self, access_token: str) -> str:
        """Verify an access token and return the user's id.

        Args:
            access_token: The encoded token.

        Returns:
            The `sub` claim.

        Raises:
            InvalidToken: The token fails any check.
            KeysUnavailable: The realm's keys cannot be fetched.
        """
        return str(self.verify(access_token)["sub"])

    def close(self) -> None:
        """Close the HTTP client."""
        self._http.close()

    def _key(self, kid: str) -> Any:
        with self._lock:
            key = self._keys.get(kid)
            recently = (
                self._fetched_at is not None
                and time.monotonic() - self._fetched_at < REFETCH_SECONDS
            )
        if key is not None:
            return key
        if not recently:
            self._fetch()
            with self._lock:
                key = self._keys.get(kid)
        if key is None:
            raise InvalidToken(f"no realm signing key {kid!r}")
        return key

    def _fetch(self) -> None:
        try:
            response = self._http.get(self._jwks_url)
            response.raise_for_status()
            jwks = jwt.PyJWKSet.from_dict(response.json())
        except (httpx.HTTPError, ValueError, jwt.PyJWTError) as error:
            raise KeysUnavailable(f"realm signing keys unavailable: {error}") from error
        keys = {
            jwk.key_id: jwk.key
            for jwk in jwks.keys
            if jwk.key_id and jwk.public_key_use in (None, "sig")
        }
        with self._lock:
            self._keys = keys
            self._fetched_at = time.monotonic()
