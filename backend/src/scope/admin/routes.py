"""Admin routes for documents and permissions; every decision is the authorization layer's."""

import json
from dataclasses import asdict
from typing import Annotated, Any

from auth import ADMIN_ACTIONS, Action, AuthorizationLayer, EntitlementLookupFailed, ScopeToken
from fastapi import (
    APIRouter,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from pydantic import BaseModel

from scope.access import Caller
from scope.admin.catalogue import (
    CatalogueError,
    DocumentCatalogue,
    DocumentExists,
    DocumentNotFound,
    Entry,
)
from scope.admin.jobs import IndexingJob

router = APIRouter(prefix="/admin")


class TagsBody(BaseModel):
    """Tags proposed for a document: a list of combinations, checked by the catalogue so every
    problem is named."""

    tags: Any


class RefreshBody(BaseModel):
    """Whose token to drop, by username; everyone's when user is omitted."""

    user: str | None = None


def _layer(request: Request) -> AuthorizationLayer:
    return request.app.state.auth


def _state(request: Request) -> tuple[DocumentCatalogue, IndexingJob]:
    return request.app.state.catalogue, request.app.state.indexing_job


def _http(error: CatalogueError) -> HTTPException:
    if isinstance(error, DocumentNotFound):
        return HTTPException(status.HTTP_404_NOT_FOUND, str(error))
    if isinstance(error, DocumentExists):
        return HTTPException(status.HTTP_409_CONFLICT, str(error))
    return HTTPException(status.HTTP_400_BAD_REQUEST, str(error))


def _require(request: Request, token: ScopeToken, action: Action, *tag_sets: dict) -> None:
    """Refuse with 403 unless the action is allowed on every tag set; each check is logged."""
    for tags in tag_sets:
        decision = _layer(request).authorise(token, action, tags)
        if not decision.allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, decision.reason)


def _require_admin(request: Request, token: ScopeToken) -> None:
    """Refuse with 403 unless some grant of the caller allows create, change or delete."""
    if not _layer(request).may_administer(token):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "your roles allow no document administration"
        )


def _subject(request: Request, username: str) -> str:
    """A username's id in the realm; 404 when there is no such user, 503 when unreadable."""
    try:
        subject = _layer(request).subject_of(username)
    except EntitlementLookupFailed as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "could not look that person up"
        ) from error
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no user {username}")
    return subject


def _managed_actions(request: Request, token: ScopeToken, tags: dict) -> list[Action]:
    """What the admin may do to a document; only decides what to show, so nothing is logged."""
    layer = _layer(request)
    return [a for a in ADMIN_ACTIONS if layer.authorise(token, a, tags, record=False).allowed]


def _start(job: IndexingJob, started: bool) -> dict:
    if not started:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "another ingestion job is running; try again shortly"
        )
    return asdict(job.status())


@router.get("/vocabulary")
def vocabulary(request: Request, token: Caller) -> list[dict]:
    """List the document attributes from the definition role, required ones first.

    Raises:
        HTTPException: 401 not signed in.
    """
    attributes = _layer(request).attributes
    return [
        {
            "name": name,
            "description": "",
            "required": name in attributes.required,
            "values": list(attributes.allowed.get(name, ())),
        }
        for name in sorted(attributes.names, key=lambda n: (n not in attributes.required, n))
    ]


@router.get("/permissions")
def permissions(request: Request, token: Caller) -> dict[str, bool]:
    """Say which admin actions the caller may take: each write on some document, and reset.

    Raises:
        HTTPException: 401 not signed in; 503 roles cannot be read.
    """
    layer = _layer(request)
    held = layer.actions_held(token)
    return {action: action in held for action in ADMIN_ACTIONS} | {"reset": layer.may_reset(token)}


@router.post("/preview")
def preview(body: TagsBody, request: Request, token: Caller) -> dict:
    """Show who will be able to read a document with these tags. Nothing is written.

    Args:
        body: The proposed tags.
        request: The incoming request.
        token: The signed-in admin's scope token.

    Returns:
        The tags, any problems with them, the granting roles and the people who hold them.

    Raises:
        HTTPException: 401 not signed in; 403 not an admin; 503 roles cannot be read.
    """
    _require_admin(request, token)
    catalogue, _ = _state(request)
    try:
        tags = catalogue.check_tags(body.tags)
    except CatalogueError as error:
        return {"tags": body.tags, "problems": str(error).split("; "), "roles": [], "readers": []}
    try:
        matches = _layer(request).readers_of(tags)
    except EntitlementLookupFailed as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "could not read the roles"
        ) from error
    readers = sorted({holder for match in matches for holder in match.role.holders})
    return {
        "tags": tags,
        "problems": [],
        "roles": [
            {
                "name": m.role.name,
                "description": m.role.description,
                "holders": m.role.holders,
                "via": m.via,
                "covers": m.covers,
            }
            for m in matches
        ],
        "readers": readers,
    }


@router.get("/documents")
def documents(request: Request, token: Caller) -> list[dict]:
    """List the documents the admin may change or delete; names and tags are scoped too.

    Raises:
        HTTPException: 401 not signed in; 403 not an admin; 400 manifest unreadable.
    """
    _require_admin(request, token)
    catalogue, _ = _state(request)
    try:
        entries = catalogue.list()
    except CatalogueError as error:
        raise _http(error) from error
    # Hide documents the admin may not change or delete: names and tags are scoped too.
    listed = []
    for entry in entries:
        may = _managed_actions(request, token, entry.tags)
        if set(may) & {"change", "delete"}:
            listed.append(asdict(entry) | {"may": may})
    return listed


@router.post("/documents", status_code=status.HTTP_202_ACCEPTED)
async def upload(
    request: Request,
    token: Caller,
    file: Annotated[UploadFile, File()],
    tags: Annotated[str, Form()],
    replace: Annotated[bool, Form()] = False,
) -> dict:
    """Store an uploaded file with its tags and start indexing it.

    Needs create on the new tags and, when replacing, change on the existing document's tags.

    Args:
        request: The incoming request.
        token: The signed-in admin's scope token.
        file: The uploaded file.
        tags: The tags as a JSON object.
        replace: Whether an existing document of the same name may be overwritten.

    Returns:
        The started job's status.

    Raises:
        HTTPException: 400 invalid tags or file; 401 not signed in; 403 not allowed;
            409 the name exists or another job is running.
    """
    _require_admin(request, token)
    catalogue, job = _state(request)
    try:
        checked = catalogue.check_tags(json.loads(tags))
        name = catalogue.name_for(file.filename or "")
    except json.JSONDecodeError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "tags are not valid JSON") from error
    except CatalogueError as error:
        raise _http(error) from error
    _require(request, token, "create", checked)
    if replace:
        try:
            existing: Entry | None = catalogue.get(name)
        except DocumentNotFound:
            existing = None
        if existing:
            _require(request, token, "change", existing.tags)
    if job.status().state == "running":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "another ingestion job is running; try again shortly"
        )
    limit = request.app.state.settings.admin.max_upload_megabytes * 1024 * 1024
    try:
        entry = catalogue.add(
            file.filename or "", await file.read(limit + 1), checked, replace=replace
        )
    except CatalogueError as error:
        raise _http(error) from error
    return _start(job, job.start_index(entry.name, entry.tags))


@router.put("/documents/{name:path}/tags", status_code=status.HTTP_202_ACCEPTED)
def retag(name: str, body: TagsBody, request: Request, token: Caller) -> dict:
    """Change a document's tags and re-index it; needs change on both old and new tags.

    Raises:
        HTTPException: 400 invalid tags; 401 not signed in; 403 not allowed; 404 no such
            document; 409 another job is running.
    """
    _require_admin(request, token)
    catalogue, job = _state(request)
    try:
        current = catalogue.get(name)
        new_tags = catalogue.check_tags(body.tags)
    except CatalogueError as error:
        raise _http(error) from error
    # Both sides: no one may move a document out of, or into, a scope they do not administer.
    _require(request, token, "change", current.tags, new_tags)
    if job.status().state == "running":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "another ingestion job is running; try again shortly"
        )
    entry = catalogue.retag(name, new_tags)
    return _start(job, job.start_index(entry.name, entry.tags))


@router.delete("/documents/{name:path}", status_code=status.HTTP_202_ACCEPTED)
def delete(name: str, request: Request, token: Caller) -> dict:
    """Remove a document's passages, then its file; needs delete on its tags.

    Raises:
        HTTPException: 401 not signed in; 403 not allowed; 404 no such document;
            409 another job is running.
    """
    _require_admin(request, token)
    catalogue, job = _state(request)
    try:
        entry = catalogue.get(name)
    except CatalogueError as error:
        raise _http(error) from error
    _require(request, token, "delete", entry.tags)
    # Passages first, the file after: a failure leaves the document listed and retryable.
    return _start(job, job.start_remove(name, then=lambda: catalogue.remove(name)))


@router.post("/reset", status_code=status.HTTP_202_ACCEPTED)
def reset(request: Request, token: Caller) -> dict:
    """Remove every document, passage and manifest entry; needs delete on any value.

    The check never reads the stored documents or the manifest, so outdated tags or an
    unreadable manifest cannot stop an administrator from starting again.

    Raises:
        HTTPException: 401 not signed in; 403 not allowed; 409 another job is running.
    """
    _require_admin(request, token)
    layer = _layer(request)
    decision = layer.authorise_reset(token)
    if not decision.allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, decision.reason)
    catalogue, job = _state(request)
    # Passages first, then the files: a failure leaves the documents listed and retryable.
    return _start(
        job,
        job.start_reset(
            then=catalogue.clear,
            done=lambda documents, passages: layer.record_reset(token, documents, passages),
        ),
    )


@router.get("/indexing-status")
def indexing_status(request: Request, token: Caller) -> dict:
    """Report the current or last ingestion job.

    Raises:
        HTTPException: 401 not signed in; 403 not an admin.
    """
    _require_admin(request, token)
    return asdict(_state(request)[1].status())


@router.get("/explain")
def explain(
    request: Request,
    token: Caller,
    reader: Annotated[str, Query(alias="user", min_length=1)],
    document: Annotated[str, Query(min_length=1)],
) -> dict:
    """Explain whether `reader` may read `document` now, and which permissions decide it.

    A document outside the admin's own scope is reported as not found.

    Args:
        request: The incoming request.
        token: The signed-in admin's scope token.
        reader: The person to explain for.
        document: The stored document name.

    Returns:
        The document name and the explanation.

    Raises:
        HTTPException: 401 not signed in; 403 not an admin; 404 no such document in scope;
            404 no such user; 503 that person's roles cannot be read.
    """
    _require_admin(request, token)
    catalogue, _ = _state(request)
    try:
        entry = catalogue.get(document)
    except CatalogueError as error:
        raise _http(error) from error
    # Who can read a document is itself scoped: outside the admin's scope it does not exist.
    if not set(_managed_actions(request, token, entry.tags)) & {"change", "delete"}:
        raise _http(DocumentNotFound(f"{document} is not an uploaded document"))
    try:
        explanation = _layer(request).explain(
            _subject(request, reader), entry.tags, by=token.username
        )
    except EntitlementLookupFailed as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "could not read that person's roles"
        ) from error
    return {"document": entry.name} | asdict(explanation)


@router.get("/users")
def users(request: Request, token: Caller) -> list[str]:
    """List the realm's enabled usernames, for suggestions in the admin forms.

    Raises:
        HTTPException: 401 not signed in; 403 not an admin; 503 Keycloak cannot be read.
    """
    _require_admin(request, token)
    try:
        return _layer(request).usernames()
    except EntitlementLookupFailed as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "could not read the users"
        ) from error


@router.post("/refresh-permissions")
def refresh_permissions(request: Request, token: Caller, body: RefreshBody | None = None) -> dict:
    """Make a role change in Keycloak take effect now, for one person or for everyone.

    Without it, a change in Keycloak waits for the scope token to expire.

    Args:
        request: The incoming request.
        token: The signed-in admin's scope token.
        body: Whose token to drop; everyone's when omitted.

    Returns:
        Who was refreshed and how many tokens were dropped.

    Raises:
        HTTPException: 401 not signed in; 403 not an admin; 404 no such user; 503 the user
            cannot be looked up.
    """
    _require_admin(request, token)
    target = (body.user or "").strip() if body else ""
    subject = _subject(request, target) if target else None
    dropped = _layer(request).refresh(subject, by=token.username)
    return {"user": target or "*", "tokens_dropped": dropped}
