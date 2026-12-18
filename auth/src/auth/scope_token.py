"""Scope tokens: one person's grants at one moment, cached per person for a fixed lifetime."""

import threading
from collections import OrderedDict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel

from auth.grants import Grant


def utc_now() -> datetime:
    """The current time in UTC."""
    return datetime.now(UTC)


class ScopeToken(BaseModel):
    """Everything one person may do at one moment. No grants means they may see nothing."""

    user_id: str
    username: str = ""
    grants: list[Grant]
    issued_at: datetime
    expires_at: datetime
    source: Literal["live", "cache"] = "live"

    @property
    def is_empty(self) -> bool:
        """True when the person holds no grants."""
        return not self.grants

    def is_expired(self, now: datetime | None = None) -> bool:
        """Whether the token may no longer be used.

        Args:
            now: The moment to check against; the current time when omitted.

        Returns:
            True from `expires_at` onwards.
        """
        return (now or datetime.now(UTC)) >= self.expires_at


Resolver = Callable[[str], tuple[str, list[Grant]]]


class TokenCache:
    """Per-person scope tokens, least recently used first out.

    The token lifetime is how long a permission withdrawn in Keycloak keeps working here.
    """

    def __init__(
        self,
        resolve: Resolver,
        lifetime_seconds: int,
        max_users: int,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        """Create an empty cache.

        Args:
            resolve: Gives a subject's username and grants when no token is cached; raises
                EntitlementLookupFailed when it cannot.
            lifetime_seconds: How long a token is reused before Keycloak is asked again.
            max_users: How many people's tokens are kept before the oldest is dropped.
            now: The clock, replaceable in tests.
        """
        self._resolve = resolve
        self._lifetime = timedelta(seconds=lifetime_seconds)
        self._max_users = max_users
        self._now = now
        self._tokens: OrderedDict[str, ScopeToken] = OrderedDict()
        # Guards the dict only; lookups run outside it so one slow lookup blocks nobody.
        self._lock = threading.Lock()

    def get(self, subject: str) -> ScopeToken:
        """Return the person's current token, never an expired one.

        A failed lookup is not cached, so an expired token is never used as a fallback.

        Args:
            subject: The person's user id.

        Returns:
            A cached copy marked "cache", or a new token marked "live".

        Raises:
            EntitlementLookupFailed: Keycloak could not answer.
        """
        moment = self._now()
        with self._lock:
            held = self._tokens.get(subject)
            if held is not None and not held.is_expired(moment):
                self._tokens.move_to_end(subject)
                return held.model_copy(update={"source": "cache"})
            self._tokens.pop(subject, None)

        username, grants = self._resolve(subject)
        token = ScopeToken(
            user_id=subject,
            username=username,
            grants=grants,
            issued_at=moment,
            expires_at=moment + self._lifetime,
        )
        with self._lock:
            self._tokens[subject] = token
            while len(self._tokens) > self._max_users:
                self._tokens.popitem(last=False)
        return token

    def invalidate(self, subject: str) -> bool:
        """Drop one person's token so their next request reads Keycloak.

        Args:
            subject: The person's user id.

        Returns:
            True if a token was held.
        """
        with self._lock:
            return self._tokens.pop(subject, None) is not None

    def invalidate_all(self) -> int:
        """Drop every token.

        Returns:
            How many tokens were held.
        """
        with self._lock:
            held = len(self._tokens)
            self._tokens.clear()
            return held

    def __len__(self) -> int:
        return len(self._tokens)
