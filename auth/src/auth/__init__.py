"""Public interface of the authorization propagation layer for retrieval pipelines."""

from auth.authorization_layer import ADMIN_ACTIONS, AuthorizationLayer
from auth.entitlements import EntitlementLookupFailed, KeycloakConfig
from auth.grants import (
    Action,
    Attributes,
    Decision,
    Explanation,
    Grant,
    InvalidTags,
    Role,
    RoleMatch,
    check_tags,
)
from auth.identity import InvalidToken, KeysUnavailable
from auth.scope_token import ScopeToken
from auth.store_filter import FilterOutcome

__all__ = [
    "ADMIN_ACTIONS",
    "Action",
    "Attributes",
    "AuthorizationLayer",
    "Decision",
    "EntitlementLookupFailed",
    "Explanation",
    "FilterOutcome",
    "Grant",
    "InvalidTags",
    "InvalidToken",
    "KeycloakConfig",
    "KeysUnavailable",
    "Role",
    "RoleMatch",
    "ScopeToken",
    "check_tags",
]
