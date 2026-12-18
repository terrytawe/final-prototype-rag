"""The authorization layer: the one object a retrieval pipeline talks to."""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from auth import checks
from auth.audit import DecisionLog
from auth.entitlements import (
    TIMEOUT_SECONDS,
    EntitlementLookupFailed,
    Entitlements,
    KeycloakConfig,
)
from auth.grants import (
    DEFINITION_ROLE,
    Action,
    Attributes,
    Decision,
    Definition,
    Explanation,
    Grant,
    Role,
    RoleMatch,
    Tags,
    authorise,
    combinations_of,
    covers_all,
    definition_from_role,
    explain,
    grant_from_role,
    grants_from_roles,
    roles_granting,
    to_dicts,
)
from auth.identity import TokenVerifier
from auth.scope_token import ScopeToken, TokenCache, utc_now
from auth.store_filter import FilterOutcome, build_filter, combinations_from_metadata

ADMIN_ACTIONS: tuple[Action, ...] = ("create", "change", "delete")


class AuthorizationLayer:
    """Reads roles from Keycloak, decides from one scope token, and enforces at every step.

    `entitlements` is the information point, `grants` the decision point, and the store filter,
    result check, citation check and write checks the enforcement points.
    """

    def __init__(
        self,
        entitlements: Entitlements,
        verifier: TokenVerifier,
        definition: Definition,
        lifetime_seconds: int,
        max_users: int,
        log: DecisionLog | None = None,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        """Create a layer.

        Args:
            entitlements: Where users and roles are read from.
            verifier: Checks access tokens.
            definition: The authorization object's attributes and activities.
            lifetime_seconds: How long a scope token is reused.
            max_users: How many people's tokens are cached.
            log: Where decisions are recorded; the logger only when omitted.
            now: The clock, replaceable in tests.
        """
        self._entitlements = entitlements
        self._verifier = verifier
        self._definition = definition
        self._tokens = TokenCache(self._resolve, lifetime_seconds, max_users, now)
        self.log = log or DecisionLog()

    @classmethod
    def from_keycloak(
        cls,
        config: KeycloakConfig,
        lifetime_seconds: int,
        max_users: int,
        audit_path: Path | None = None,
        client: httpx.Client | None = None,
    ) -> AuthorizationLayer:
        """Create a layer for a realm, reading the attribute definition once.

        Args:
            config: The realm and clients.
            lifetime_seconds: How long a scope token is reused.
            max_users: How many people's tokens are cached.
            audit_path: The JSON-lines decision log; the logger only when None.
            client: The HTTP client, replaceable in tests.

        Returns:
            A ready layer.

        Raises:
            EntitlementLookupFailed: The definition role cannot be read or is malformed, so no
                document could be checked.
        """
        http = client or httpx.Client(timeout=TIMEOUT_SECONDS)
        entitlements = Entitlements(config, http)
        try:
            definition = definition_from_role(entitlements.role(DEFINITION_ROLE))
        except EntitlementLookupFailed:
            http.close()
            raise
        return cls(
            entitlements,
            TokenVerifier(config, http),
            definition,
            lifetime_seconds,
            max_users,
            DecisionLog(audit_path),
        )

    @property
    def attributes(self) -> Attributes:
        """The document attributes, from the definition role."""
        return self._definition.attributes

    def scope(self, access_token: str) -> ScopeToken:
        """Verify an access token and return its holder's current scope token.

        Args:
            access_token: The encoded token from the Authorization header.

        Returns:
            The scope token; it has no grants when the person holds no roles.

        Raises:
            InvalidToken: The access token fails verification.
            KeysUnavailable: The realm's signing keys cannot be fetched.
            EntitlementLookupFailed: Keycloak cannot answer. Never read that as "nothing".
        """
        return self.scope_for_subject(self._verifier.subject(access_token))

    def scope_for_subject(self, subject: str) -> ScopeToken:
        """Return a user's current scope token, cached for the configured lifetime.

        Args:
            subject: The user's id in the realm.

        Returns:
            The scope token; it has no grants when the person holds no roles, is disabled or
            does not exist.

        Raises:
            EntitlementLookupFailed: Keycloak cannot answer. Never read that as "nothing".
        """
        try:
            return self._tokens.get(subject)
        except EntitlementLookupFailed as error:
            self.log.record("lookup_failed", subject, reason=str(error))
            raise

    def subject_of(self, username: str) -> str | None:
        """Find a user's id from their username.

        Args:
            username: The username.

        Returns:
            The id, or None when the realm has no such user.

        Raises:
            EntitlementLookupFailed: Keycloak cannot answer.
        """
        return self._entitlements.subject_of(username)

    def usernames(self) -> list[str]:
        """Every enabled user's username, sorted; for suggestions in admin forms.

        Raises:
            EntitlementLookupFailed: Keycloak cannot answer.
        """
        return sorted(user.username for user in self._entitlements.users() if user.enabled)

    def refresh(self, subject: str | None = None, by: str = "") -> int:
        """Make a change in Keycloak take effect now by dropping cached tokens.

        Args:
            subject: The user whose token is dropped; everyone's when None.
            by: Who asked, for the log.

        Returns:
            How many tokens were dropped.
        """
        dropped = (
            int(self._tokens.invalidate(subject))
            if subject is not None
            else self._tokens.invalidate_all()
        )
        self.log.record("refresh", subject or "*", by=by, tokens_dropped=dropped)
        return dropped

    @staticmethod
    def actions_held(token: ScopeToken) -> set[Action]:
        """Every action any of the person's grants allows, whatever the document."""
        return {action for grant in token.grants for action in grant.actions}

    def may_read(self, token: ScopeToken) -> bool:
        """Whether any grant allows display at all."""
        return "display" in self.actions_held(token)

    def may_administer(self, token: ScopeToken) -> bool:
        """Whether any grant allows create, change or delete at all."""
        return bool(self.actions_held(token) & set(ADMIN_ACTIONS))

    def read_filter(self, token: ScopeToken) -> FilterOutcome:
        """Compile the token into a store filter.

        Args:
            token: The person's scope token.

        Returns:
            "nothing" (do not query), "everything" (query unfiltered) or "restricted" with
            the filter to pass to the store.
        """
        return build_filter(token, self.attributes)

    def reached_by(self, token: ScopeToken, metadata: Mapping[str, Any]) -> list[str]:
        """Name the permissions through which the person may read a stored record."""
        return checks.reached_by(token, metadata, self.attributes)

    def verify(self, token: ScopeToken, metadata: Mapping[str, Any]) -> bool:
        """Whether some grant lets the person read a stored record."""
        return checks.verify(token, metadata, self.attributes)

    def admit[T](
        self, token: ScopeToken, records: Sequence[T], metadata_of: Callable[[T], Mapping]
    ) -> tuple[list[T], list[T]]:
        """Split the records a store returned into those the token reaches and those it does not.

        The filter should already have excluded the second group; any record there means the
        store or the filter is wrong, so it is dropped and logged as a violation.

        Args:
            token: The person's scope token.
            records: What the store returned.
            metadata_of: Gives a record's stored metadata.

        Returns:
            The records kept, and the records dropped.
        """
        kept, dropped = checks.admit(token, records, metadata_of, self.attributes)
        if dropped:
            self.log.record(
                "violation",
                _who(token),
                subject=token.user_id,
                stage="store results",
                dropped=len(dropped),
                tags=[
                    combinations_from_metadata(metadata_of(record), self.attributes)
                    for record in dropped
                ],
            )
        return kept, dropped

    @staticmethod
    def cited_documents(answer: str) -> list[str]:
        """File names cited in brackets, without any folder, in order of first citation."""
        return checks.cited_documents(answer)

    @staticmethod
    def cited_passages(answer: str) -> list[int]:
        """Passage numbers cited in brackets, such as the 2 and 3 in "[2, 3]"."""
        return checks.cited_passages(answer)

    @staticmethod
    def unprovided_citations(answer: str, provided: Sequence[str]) -> list[str]:
        """Citations that point outside the passages given to the model; see `checks`."""
        return checks.unprovided_citations(answer, provided)

    def record_read(
        self,
        token: ScopeToken,
        outcome: FilterOutcome,
        returned: Sequence[tuple[str, str, Mapping[str, Any]]],
        dropped: int = 0,
        unprovided: Sequence[str] = (),
        question: str = "",
    ) -> None:
        """Log one read: the token, the filter it became, and why each passage was let through.

        Args:
            token: The person's scope token.
            outcome: The filter the token compiled to.
            returned: (passage id, document name, stored metadata) for each passage used.
            dropped: How many records the result check removed.
            unprovided: Citations that pointed outside the passages given.
            question: The question asked.
        """
        self.log.record(
            "read",
            _who(token),
            subject=token.user_id,
            question=question,
            token={
                "issued_at": token.issued_at,
                "expires_at": token.expires_at,
                "from": token.source,
                "grants": [g.provenance for g in token.grants],
            },
            filter={"kind": outcome.kind, "where": outcome.where},
            passages=[
                {"id": pid, "document": doc, "via": self.reached_by(token, metadata)}
                for pid, doc, metadata in returned
            ],
            dropped=dropped,
            citations="withheld" if unprovided else "ok",
            unprovided=list(unprovided),
        )

    def authorise(
        self, token: ScopeToken, action: Action, tags: Tags, *, record: bool = True
    ) -> Decision:
        """Decide a write on a document with these tags.

        Args:
            token: The person's scope token.
            action: create, change or delete.
            tags: The document's tags.
            record: False for checks that only decide what to show, such as a document list.

        Returns:
            Allowed, or refused with a reason.
        """
        decision = authorise(token.grants, action, tags, self.attributes)
        if record:
            self.log.record(
                "write",
                _who(token),
                subject=token.user_id,
                action=action,
                tags=to_dicts(combinations_of(tags, self.attributes), self.attributes),
                allowed=decision.allowed,
                reason=decision.reason,
            )
        return decision

    def may_reset(self, token: ScopeToken) -> bool:
        """Whether one grant allows deleting every possible document; nothing is logged."""
        return any(covers_all(grant, "delete", self.attributes) for grant in token.grants)

    def authorise_reset(self, token: ScopeToken) -> Decision:
        """Decide a reset of the whole system and log the decision.

        A reset deletes every document, so it needs one grant that deletes documents with any
        values. It does not look at the stored documents, so ones with outdated tags cannot
        block it.

        Args:
            token: The person's scope token.

        Returns:
            Allowed, or refused with a reason.
        """
        via = [g.provenance for g in token.grants if covers_all(g, "delete", self.attributes)]
        decision = (
            Decision(True)
            if via
            else Decision(False, "resetting needs a permission to delete documents of any value")
        )
        self.log.record(
            "write",
            _who(token),
            subject=token.user_id,
            action="reset",
            allowed=decision.allowed,
            reason=decision.reason,
            via=via,
        )
        return decision

    def record_reset(self, token: ScopeToken, documents: int, passages: int) -> None:
        """Log a finished reset: who ran it and what it removed.

        Args:
            token: The scope token of the person who ran it.
            documents: How many uploaded files were deleted.
            passages: How many passages were deleted from the store.
        """
        self.log.record(
            "reset", _who(token), subject=token.user_id, documents=documents, passages=passages
        )

    def explain(
        self, subject: str, tags: Tags, action: Action = "display", by: str = ""
    ) -> Explanation:
        """Explain whether a person may take an action on these tags now, and through what.

        Args:
            subject: The user's id.
            tags: The document's tags.
            action: The action to explain.
            by: Who asked, for the log.

        Returns:
            The decision with each permission's verdict.

        Raises:
            EntitlementLookupFailed: The person's roles cannot be read.
        """
        token = self.scope_for_subject(subject)
        explanation = explain(_who(token), token.grants, action, tags, self.attributes)
        self.log.record(
            "explain",
            _who(token),
            subject=subject,
            by=by,
            action=action,
            tags=explanation.tags,
            allowed=explanation.allowed,
        )
        return explanation

    def roles(self) -> list[Role]:
        """Every authorization role with its grant and the enabled users who hold it today.

        Returns:
            One entry per authorization role, sorted by name.

        Raises:
            EntitlementLookupFailed: Keycloak cannot be read or a role cannot be mapped.
        """
        grants = {}
        descriptions = {}
        for role in self._entitlements.roles():
            if (grant := grant_from_role(role, self._definition)) is not None:
                grants[role.name] = grant
                descriptions[role.name] = role.description
        holders: dict[str, list[str]] = {name: [] for name in grants}
        for user in self._entitlements.users():
            if not user.enabled:
                continue
            for role in self._entitlements.roles_of(user.id):
                if role.name in holders:
                    holders[role.name].append(user.username)
        return [
            Role(
                name=name,
                description=descriptions[name],
                grants=[grants[name]],
                holders=sorted(holders[name]),
            )
            for name in sorted(grants)
        ]

    def readers_of(self, tags: Tags) -> list[RoleMatch]:
        """Find the roles that would let their holders read a document with these tags.

        Args:
            tags: The proposed tags.

        Returns:
            Each granting role with the permissions that grant it.

        Raises:
            EntitlementLookupFailed: Keycloak cannot be read.
        """
        return roles_granting(tags, self.roles(), self.attributes)

    def check_reachable(self) -> None:
        """Raise EntitlementLookupFailed if Keycloak does not answer the service account."""
        self._entitlements.check_reachable()

    def close(self) -> None:
        """Release the HTTP connections."""
        self._entitlements.close()
        self._verifier.close()

    def _resolve(self, subject: str) -> tuple[str, list[Grant]]:
        user = self._entitlements.user(subject)
        if user is None:
            return "", []
        if not user.enabled:
            return user.username, []
        return user.username, grants_from_roles(
            self._entitlements.roles_of(subject), self._definition
        )


def _who(token: ScopeToken) -> str:
    return token.username or token.user_id
