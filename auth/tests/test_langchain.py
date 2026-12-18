"""A LangChain chain using the scoped retriever only ever receives what the user's roles reach."""

import pytest
from keycloak_fake import subject

pytest.importorskip("langchain_core")

from langchain_core.documents import Document  # noqa: E402
from langchain_core.vectorstores import VectorStore  # noqa: E402

from auth.integrations.langchain import ScopedRetriever  # noqa: E402
from auth.store_filter import document_metadata  # noqa: E402

HR_1 = [{"area": "hr", "level": "1"}]
IT_2 = [{"area": "it", "level": "2"}]


class Store(VectorStore):
    def __init__(self, documents):
        self.documents = documents
        self.calls = []

    def similarity_search(self, query, k=4, **kwargs):
        self.calls.append({"k": k, **kwargs})
        return self.documents[:k]

    def add_texts(self, texts, metadatas=None, **kwargs):
        raise NotImplementedError

    @classmethod
    def from_texts(cls, texts, embedding, metadatas=None, **kwargs):
        raise NotImplementedError


@pytest.fixture
def layer(realm):
    return realm.layer()


def doc(layer, name, tags):
    return Document(
        page_content=name,
        id=name,
        metadata=document_metadata(tags, layer.attributes) | {"document_name": name},
    )


def test_the_filter_reaches_the_store(layer):
    store = Store([doc(layer, "a.pdf", HR_1)])
    retriever = ScopedRetriever(layer=layer, vectorstore=store, subject=subject("john"), k=2)
    assert [d.id for d in retriever.invoke("budget")] == ["a.pdf"]
    assert (
        store.calls[0]["filter"]
        == layer.read_filter(layer.scope_for_subject(subject("john"))).where
    )
    assert store.calls[0]["k"] == 2


def test_a_store_that_ignores_the_filter_still_leaks_nothing(layer):
    store = Store([doc(layer, "a.pdf", HR_1), doc(layer, "b.pdf", IT_2)])
    retriever = ScopedRetriever(layer=layer, vectorstore=store, subject=subject("john"))
    assert [d.id for d in retriever.invoke("budget")] == ["a.pdf"]


def test_nothing_in_scope_never_calls_the_store(layer):
    store = Store([doc(layer, "a.pdf", HR_1)])
    assert (
        ScopedRetriever(layer=layer, vectorstore=store, subject=subject("terry")).invoke("q") == []
    )
    assert store.calls == []


def test_everything_in_scope_sends_no_filter(layer):
    store = Store([doc(layer, "a.pdf", HR_1), doc(layer, "b.pdf", IT_2)])
    retriever = ScopedRetriever(layer=layer, vectorstore=store, subject=subject("james"))
    assert len(retriever.invoke("q")) == 2
    assert "filter" not in store.calls[0]
