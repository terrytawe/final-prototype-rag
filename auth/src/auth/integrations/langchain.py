"""The layer as a LangChain retriever, so an existing chain gains scoped retrieval unchanged."""

from typing import Any

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_core.vectorstores import VectorStore
from pydantic import ConfigDict


class ScopedRetriever(BaseRetriever):
    """Retrieves only what `subject`'s roles reach; the token is looked up on every query.

    The filter is in Chroma's `where` syntax, so the vector store must be Chroma-backed and its
    records stored with `auth.store_filter.document_metadata`.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    layer: Any  # AuthorizationLayer; Any so pydantic does not try to validate it
    vectorstore: VectorStore
    subject: str
    k: int = 4

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        token = self.layer.scope_for_subject(self.subject)
        outcome = self.layer.read_filter(token)
        if outcome.kind == "nothing":
            self.layer.record_read(token, outcome, [], question=query)
            return []
        search: dict[str, Any] = {"k": self.k}
        if outcome.kind == "restricted":
            search["filter"] = outcome.where
        found = self.vectorstore.similarity_search(query, **search)
        kept, dropped = self.layer.admit(token, found, lambda document: document.metadata)
        self.layer.record_read(
            token,
            outcome,
            [(str(d.id or ""), str(d.metadata.get("document_name", "")), d.metadata) for d in kept],
            dropped=len(dropped),
            question=query,
        )
        return kept
