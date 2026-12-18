"""Embed the question, search only inside the layer's filter, and answer from what was found."""

from dataclasses import dataclass, field
from typing import Any

import anthropic
import chromadb
import ollama
from auth import FilterOutcome

from scope.settings import ConfigurationError, Settings

EXCERPT_CHARACTERS = 400

# "Do not mention other material": what the model was not given is what this person may not see.
INSTRUCTION = """\
Answer the question using only the passages provided.
- Use only what the passages say; add nothing from your own knowledge.
- If the passages do not answer the question, say so plainly and stop.
- Do not speculate about, or mention, material you were not given.
- Cite the document name in brackets after each claim drawn from it.
- Answer briefly, in plain prose.
"""

NOTHING_REACHABLE = "Nothing you have access to covers that question."
WITHHELD = (
    "The answer cited material that was not among the passages you may read, so it was withheld."
)
NOTHING_RELEVANT = "Nothing in the documents you have access to answers that question."
DECLINED = "The answer model declined to answer this question."


class EmbeddingFailed(Exception):
    """Raised when Ollama cannot embed, or returns the wrong number of vectors."""

    pass


class SearchFailed(Exception):
    """Raised when the vector store cannot be opened, counted, filtered or searched."""

    pass


class GenerationFailed(Exception):
    """Raised when the answer model cannot be reached, fails, or returns an empty answer."""

    pass


class Embedder:
    """The one embedding client; indexing and search must share a model or vectors won't compare."""

    def __init__(self, host: str, model: str, timeout_seconds: float) -> None:
        """Create the client.

        Args:
            host: The Ollama URL.
            model: The embedding model name.
            timeout_seconds: How long one embedding call may take.
        """
        self.model = model
        self._client = ollama.Client(host=host, timeout=timeout_seconds)

    @classmethod
    def from_settings(cls, settings: Settings) -> Embedder:
        """Create the client from the embedding settings."""
        config = settings.embedding_model
        return cls(config.host, config.name, config.timeout_seconds)

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed several texts in one call.

        Args:
            texts: The texts to embed.

        Returns:
            One vector per text, in order; an empty list for no texts.

        Raises:
            EmbeddingFailed: Ollama fails or returns a different number of vectors.
        """
        if not texts:
            return []
        try:
            vectors = self._client.embed(model=self.model, input=texts).embeddings
        except Exception as error:
            raise EmbeddingFailed(f"Ollama could not embed with {self.model}: {error}") from error
        if len(vectors) != len(texts):
            raise EmbeddingFailed(f"Ollama returned {len(vectors)} vectors for {len(texts)} texts")
        return [list(vector) for vector in vectors]

    def embed_one(self, text: str) -> list[float]:
        """Embed one text; raises EmbeddingFailed like `embed`."""
        return self.embed([text])[0]


@dataclass(frozen=True)
class Passage:
    """One retrieved passage with the metadata it was stored with."""

    document_name: str
    passage_id: str
    text: str
    similarity: float | None
    # As stored: the layer reads the document's tags back from it to check the passage.
    metadata: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def excerpt(self) -> str:
        """The passage on one line, cut to EXCERPT_CHARACTERS for display."""
        collapsed = " ".join(self.text.split())
        if len(collapsed) <= EXCERPT_CHARACTERS:
            return collapsed
        return collapsed[:EXCERPT_CHARACTERS].rstrip() + "..."


@dataclass(frozen=True)
class Counts:
    """Passages in the store, inside the caller's filter, and given to the model."""

    total_passages: int
    passed_filter: int
    sent_to_model: int


class DocumentSearch:
    """Holds no per-request state: each call brings its own filter."""

    def __init__(self, collection: Any, embedder: Embedder, limit: int) -> None:
        """Create a search.

        Args:
            collection: The open Chroma collection.
            embedder: The embedding client indexing used.
            limit: The most passages one search returns.
        """
        self.collection = collection
        self._embedder = embedder
        self._limit = limit

    @classmethod
    def open(cls, settings: Settings, embedder: Embedder) -> DocumentSearch:
        """Open the collection, creating it empty on first start.

        Args:
            settings: The application settings.
            embedder: The embedding client.

        Returns:
            A ready search.

        Raises:
            SearchFailed: The store cannot be opened.
        """
        settings.vector_store.path.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(path=str(settings.vector_store.path))
        try:
            collection = client.get_or_create_collection(
                settings.vector_store.collection_name, metadata={"hnsw:space": "cosine"}
            )
        except Exception as error:
            raise SearchFailed(f"vector store {settings.vector_store.path}: {error}") from error
        return cls(collection, embedder, settings.retrieval.passages_sent_to_model)

    def count(self) -> int:
        """Count every passage in the store; raises SearchFailed if it cannot."""
        try:
            return self.collection.count()
        except Exception as error:
            raise SearchFailed(f"the store could not be counted: {error}") from error

    def search(self, outcome: FilterOutcome, question: str) -> tuple[list[Passage], Counts]:
        """Find the passages closest to the question, inside the caller's filter only.

        Args:
            outcome: The caller's filter; "nothing" never reaches the store.
            question: The question to embed.

        Returns:
            The passages found and the counts behind them.

        Raises:
            SearchFailed: The store cannot be counted or searched.
            EmbeddingFailed: The question cannot be embedded.
        """
        if outcome.kind == "nothing":
            return [], Counts(0, 0, 0)

        total = self.count()
        passed = total if outcome.kind == "everything" else self._count_matching(outcome.where)
        if passed == 0:
            return [], Counts(total, 0, 0)

        vector = self._embedder.embed_one(question)
        try:
            results = self.collection.query(
                query_embeddings=[vector],
                n_results=min(self._limit, passed),
                where=outcome.where,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as error:
            raise SearchFailed(f"the store could not be searched: {error}") from error

        passages = [
            Passage(
                document_name=str(metadata.get("document_name", "unknown")),
                passage_id=passage_id,
                text=text or "",
                # Valid because indexing creates the collection with cosine distance.
                similarity=round(1.0 - distance, 4),
                metadata=dict(metadata),
            )
            for passage_id, text, metadata, distance in zip(
                results["ids"][0],
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
                strict=True,
            )
        ]
        return passages, Counts(total, passed, len(passages))

    def _count_matching(self, where: dict[str, Any] | None) -> int:
        try:
            return len(self.collection.get(where=where, include=[])["ids"])
        except Exception as error:
            raise SearchFailed(f"the store could not be filtered: {error}") from error


class AnswerBuilder:
    """Answers from filtered passages only; the model never sees the token or the filter."""

    def __init__(self, provider: str, model: str, max_tokens: int, client: Any) -> None:
        """Create the answer builder.

        Args:
            provider: "anthropic" or "ollama".
            model: The answer model name.
            max_tokens: The longest answer the model may write.
            client: The provider's client.
        """
        self._provider = provider
        self._model = model
        self._max_tokens = max_tokens
        self._client = client

    @classmethod
    def from_settings(cls, settings: Settings) -> AnswerBuilder:
        """Create the builder for the configured provider.

        Raises:
            ConfigurationError: The provider is Anthropic and ANTHROPIC_API_KEY is not set.
        """
        config = settings.generation_model
        if config.provider == "ollama":
            client = ollama.Client(host=config.host or settings.embedding_model.host)
        else:
            key = settings.secrets.anthropic_api_key
            if key is None:
                raise ConfigurationError("ANTHROPIC_API_KEY is not set")
            client = anthropic.Anthropic(api_key=key.get_secret_value())
        return cls(config.provider, config.name, config.max_tokens, client)

    def answer(self, question: str, passages: list[Passage], counts: Counts) -> str:
        """Answer from the given passages only.

        Args:
            question: The question.
            passages: The passages the caller may read, after the result check.
            counts: Used to tell "nothing reachable" from "nothing relevant".

        Returns:
            The model's answer, or a fixed message when there are no passages or it declines.

        Raises:
            GenerationFailed: The model fails or returns an empty answer.
        """
        # No passages means no model call: an ungrounded model would answer anyway.
        if not passages:
            return NOTHING_REACHABLE if counts.passed_filter == 0 else NOTHING_RELEVANT
        prompt = build_prompt(question, passages)
        text = (
            self._ask_ollama(prompt) if self._provider == "ollama" else self._ask_anthropic(prompt)
        )
        if not text.strip():
            raise GenerationFailed(f"{self._model} returned an empty answer")
        return text.strip()

    def _ask_anthropic(self, prompt: str) -> str:
        try:
            message = self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=INSTRUCTION,
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.APIStatusError as error:
            raise GenerationFailed(
                f"Anthropic answered {error.status_code}: {error.message}"
            ) from error
        except anthropic.APIConnectionError as error:
            raise GenerationFailed("Anthropic could not be reached") from error
        if message.stop_reason == "refusal":
            return DECLINED
        return "".join(block.text for block in message.content if block.type == "text")

    def _ask_ollama(self, prompt: str) -> str:
        try:
            response = self._client.chat(
                model=self._model,
                messages=[
                    {"role": "system", "content": INSTRUCTION},
                    {"role": "user", "content": prompt},
                ],
                options={"temperature": 0, "num_predict": self._max_tokens},
            )
        except Exception as error:
            raise GenerationFailed(
                f"Ollama could not answer with {self._model}: {error}"
            ) from error
        return response.message.content or ""


def build_prompt(question: str, passages: list[Passage]) -> str:
    """Number the passages, name each one's document, and append the question."""
    blocks = [f"[{n}] from {p.document_name}\n{p.text}" for n, p in enumerate(passages, start=1)]
    return "Passages:\n\n" + "\n\n".join(blocks) + "\n\nQuestion:\n" + question.strip()
