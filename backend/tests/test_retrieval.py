"""Search and answer: the store is queried only inside the filter; no passages, no model call."""

from types import SimpleNamespace

import ollama
import pytest
from auth.grants import ANY
from auth.store_filter import build_filter
from conftest import ATTRIBUTES, grant, token

from scope.retrieval import (
    DECLINED,
    NOTHING_REACHABLE,
    NOTHING_RELEVANT,
    AnswerBuilder,
    Counts,
    DocumentSearch,
    Embedder,
    EmbeddingFailed,
    GenerationFailed,
    Passage,
)


class FakeCollection:
    def __init__(self, total=3, matching=("a", "b")):
        self.total, self.matching, self.calls = total, list(matching), []

    def count(self):
        self.calls.append("count")
        return self.total

    def get(self, where, include):
        self.calls.append("get")
        return {"ids": self.matching}

    def query(self, **kwargs):
        self.calls.append(("query", kwargs["where"], kwargs["n_results"]))
        long_text = "word " * 200
        return {
            "ids": [["a"]],
            "documents": [[long_text]],
            "metadatas": [[{"document_name": "x.md"}]],
            "distances": [[0.25]],
        }


class FakeEmbedder:
    def __init__(self):
        self.questions = []

    def embed_one(self, text):
        self.questions.append(text)
        return [0.1, 0.2]


def scoped(*grants):
    return build_filter(token(*grants), ATTRIBUTES)


def make_search(collection):
    embedder = FakeEmbedder()
    return DocumentSearch(collection, embedder, limit=6), embedder


def test_a_token_reaching_nothing_never_touches_the_store_or_the_embedder():
    collection = FakeCollection()
    search, embedder = make_search(collection)
    passages, counts = search.search(scoped(grant("change", country=ANY, sector=ANY)), "q")
    assert (passages, counts) == ([], Counts(0, 0, 0))
    assert collection.calls == [] and embedder.questions == []


def test_restricted_token_queries_with_its_filter():
    collection = FakeCollection()
    search, _ = make_search(collection)
    passages, counts = search.search(scoped(grant(country="KE", sector="ENERGY")), "q")
    _, where, n_results = collection.calls[-1]
    assert where is not None and n_results == 2
    assert counts == Counts(3, 2, 1)
    assert passages[0].similarity == 0.75


def test_unrestricted_token_queries_without_a_filter():
    collection = FakeCollection()
    search, _ = make_search(collection)
    search.search(scoped(grant(country=ANY, sector=ANY)), "q")
    assert "get" not in collection.calls and collection.calls[-1][1] is None


def test_nothing_matching_skips_embedding():
    search, embedder = make_search(FakeCollection(matching=[]))
    assert search.search(scoped(grant(country="KE", sector="ENERGY")), "q")[1] == Counts(3, 0, 0)
    assert embedder.questions == []


def test_excerpt_is_short_but_the_model_gets_the_whole_passage():
    passage = Passage("x.md", "a", "word " * 200, None)
    assert len(passage.excerpt) <= 403
    builder, client = anthropic_builder(text="An answer.")
    builder.answer("q", [passage], Counts(1, 1, 1))
    assert passage.text.strip() in client.prompts[0]


def anthropic_builder(text="", stop_reason="end_turn"):
    class Messages:
        def __init__(self):
            self.prompts = []

        def create(self, **kwargs):
            assert "temperature" not in kwargs
            self.prompts.append(kwargs["messages"][0]["content"])
            return SimpleNamespace(
                stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)]
            )

    messages = Messages()
    return AnswerBuilder("anthropic", "model", 100, SimpleNamespace(messages=messages)), messages


@pytest.mark.parametrize(
    "counts, expected", [(Counts(5, 0, 0), NOTHING_REACHABLE), (Counts(5, 2, 0), NOTHING_RELEVANT)]
)
def test_no_passages_means_no_model_call(counts, expected):
    builder, client = anthropic_builder()
    assert builder.answer("q", [], counts) == expected
    assert client.prompts == []


def test_refusal_and_empty_answers():
    passage = Passage("x.md", "a", "text", None)
    assert (
        anthropic_builder(stop_reason="refusal")[0].answer("q", [passage], Counts(1, 1, 1))
        == DECLINED
    )
    with pytest.raises(GenerationFailed):
        anthropic_builder(text="  ")[0].answer("q", [passage], Counts(1, 1, 1))


def embedder_returning(vectors):
    embedder = Embedder("http://ollama", "model", 1)
    embedder._client = SimpleNamespace(
        embed=lambda model, input: ollama.EmbedResponse(embeddings=vectors)
    )
    return embedder


def test_embedder_reads_the_real_response_type():
    assert embedder_returning([[1.0, 2.0]]).embed_one("x") == [1.0, 2.0]


def test_embedder_refuses_a_vector_count_mismatch():
    with pytest.raises(EmbeddingFailed):
        embedder_returning([[1.0]]).embed(["a", "b"])
