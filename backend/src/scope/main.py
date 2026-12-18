"""HTTP API: answer questions within the caller's scope, and ingest documents through /admin."""

import logging
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime
from typing import Literal

from auth import AuthorizationLayer
from fastapi import FastAPI, HTTPException, Request, status
from pydantic import BaseModel, Field

from scope.access import Caller
from scope.admin.catalogue import DocumentCatalogue
from scope.admin.jobs import IndexingJob
from scope.admin.routes import router as admin_router
from scope.retrieval import (
    WITHHELD,
    AnswerBuilder,
    DocumentSearch,
    Embedder,
    EmbeddingFailed,
    GenerationFailed,
    SearchFailed,
)
from scope.settings import get_settings

logger = logging.getLogger("scope")

# Long enough for any real question; keeps the embedding and the prompt bounded.
MAX_QUESTION_CHARACTERS = 2000


class AskRequest(BaseModel):
    """A question to answer."""

    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARACTERS)


class Source(BaseModel):
    """One passage given to the model, as shown to the user."""

    document_name: str
    passage_id: str
    excerpt: str
    similarity: float | None


class AskResponse(BaseModel):
    """The answer, its sources, and how many passages each enforcement step let through."""

    answer: str
    sources: list[Source]
    total_passages: int
    passed_filter: int
    sent_to_model: int
    scope_source: str
    scope_expires_at: datetime
    grants_held: int
    removed_by_check: int
    citation_check: Literal["ok", "withheld"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Build the layer, store, models and admin services at start-up; close the layer on exit.

    Raises:
        ConfigurationError: A setting is missing or invalid.
        EntitlementLookupFailed: The attribute definition cannot be read from Keycloak.
    """
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(), format="%(asctime)s %(levelname)-7s %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)

    layer = AuthorizationLayer.from_keycloak(
        settings.keycloak_config(),
        settings.entitlements.token_lifetime_seconds,
        settings.entitlements.cache_max_users,
        settings.audit.path,
    )
    embedder = Embedder.from_settings(settings)
    app.state.auth = layer
    app.state.embedder = embedder
    app.state.search = DocumentSearch.open(settings, embedder)
    app.state.answers = AnswerBuilder.from_settings(settings)
    app.state.settings = settings
    app.state.catalogue = DocumentCatalogue(settings, layer.attributes)
    # Reuse the search's open collection: ChromaDB wants one client per store.
    app.state.indexing_job = IndexingJob(
        settings, app.state.search.collection, embedder, layer.attributes
    )
    logger.info(
        "ready: realm %s at %s, %s passages",
        settings.keycloak.realm,
        settings.keycloak.url,
        app.state.search.count(),
    )
    try:
        yield
    finally:
        layer.close()


app = FastAPI(title="scope", lifespan=lifespan)
app.include_router(admin_router)


@app.post("/ask")
def ask(body: AskRequest, request: Request, token: Caller) -> AskResponse:
    """Answer a question from the passages the caller may read.

    Args:
        body: The question.
        request: The incoming request.
        token: The caller's scope token.

    Returns:
        The answer, its sources and the counts. An answer citing material the model was not
        given is replaced by a withheld notice.

    Raises:
        HTTPException: 401 not signed in; 403 no permission to read; 422 question empty or
            too long; 503 when the scope, the store or a model is unavailable.
    """
    state = request.app.state
    layer: AuthorizationLayer = state.auth
    if not layer.may_read(token):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "you hold no permission to read this material"
        )

    outcome = layer.read_filter(token)
    try:
        found, counts = state.search.search(outcome, body.question)
        passages, removed = layer.admit(token, found, lambda passage: passage.metadata)
        counts = replace(counts, sent_to_model=len(passages))
        answer = state.answers.answer(body.question, passages, counts)
    except (SearchFailed, EmbeddingFailed, GenerationFailed) as error:
        logger.error("question from %s failed: %s", token.username, error)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "the question could not be answered now"
        ) from error
    unprovided = layer.unprovided_citations(answer, [p.document_name for p in passages])
    if unprovided:
        answer = WITHHELD
    layer.record_read(
        token,
        outcome,
        [(p.passage_id, p.document_name, p.metadata) for p in passages],
        dropped=len(removed),
        unprovided=unprovided,
        question=body.question,
    )

    logger.info(
        "%s: %s of %s passages reachable, %s used",
        token.username,
        counts.passed_filter,
        counts.total_passages,
        counts.sent_to_model,
    )
    return AskResponse(
        answer=answer,
        sources=[
            Source(
                document_name=p.document_name,
                passage_id=p.passage_id,
                excerpt=p.excerpt,
                similarity=p.similarity,
            )
            for p in passages
        ],
        total_passages=counts.total_passages,
        passed_filter=counts.passed_filter,
        sent_to_model=counts.sent_to_model,
        scope_source=token.source,
        scope_expires_at=token.expires_at,
        grants_held=len(token.grants),
        removed_by_check=len(removed),
        citation_check="withheld" if unprovided else "ok",
    )


@app.get("/health")
def health(request: Request) -> dict[str, bool | str]:
    """Check each dependency with a cheap real call. Details go to the log, not the response.

    Args:
        request: The incoming request.

    Returns:
        "ok" or "unreachable" per dependency, and ready when all are ok.
    """
    state = request.app.state
    checks = {
        "vector_store": state.search.count,
        "embedding_model": lambda: state.embedder.embed_one("ping"),
        "entitlement_source": state.auth.check_reachable,
    }
    result: dict[str, bool | str] = {}
    for name, check in checks.items():
        try:
            check()
            result[name] = "ok"
        except Exception as error:
            logger.warning("health: %s unreachable: %s", name, error)
            result[name] = "unreachable"
    result["ready"] = all(value == "ok" for value in result.values())
    return result
