"""Who is calling, from their access token, and their scope; shared by all routes."""

import logging
from typing import Annotated

from auth import EntitlementLookupFailed, InvalidToken, KeysUnavailable, ScopeToken
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

logger = logging.getLogger("scope")

bearer = HTTPBearer(auto_error=False)


def caller(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> ScopeToken:
    """Verify the caller's access token and return their scope token.

    A failed lookup is refused, never treated as no access.

    Args:
        request: The incoming request.
        credentials: The bearer token from the Authorization header.

    Returns:
        The caller's scope token; it has no grants when they hold no roles.

    Raises:
        HTTPException: 401 when the token is missing or fails verification; 503 when the
            realm's keys or the caller's roles cannot be read.
    """
    if credentials is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "sign in first",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return request.app.state.auth.scope(credentials.credentials)
    except InvalidToken as error:
        logger.info("rejected access token: %s", error)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "your sign-in is not valid; sign in again",
            headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
        ) from error
    except (KeysUnavailable, EntitlementLookupFailed) as error:
        logger.warning("could not establish permissions: %s", error)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "could not establish your permissions"
        ) from error


Caller = Annotated[ScopeToken, Depends(caller)]
