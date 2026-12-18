"""Run an ordinary LangChain chain behind the authorization layer, once per user."""

import argparse

from auth import AuthorizationLayer, EntitlementLookupFailed
from auth.integrations.langchain import ScopedRetriever
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from langchain_ollama import OllamaEmbeddings

from scope.settings import ConfigurationError, get_settings


def sources(documents: list[Document]) -> list[str]:
    """The distinct document names among the retrieved passages, sorted."""
    return sorted({str(d.metadata.get("document_name", "?")) for d in documents})


def main() -> int:
    """Print which documents each user's chain was given; nothing in the chain knows roles.

    Returns:
        The process exit code; 1 when the vector store is empty or Keycloak cannot be read.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--users", nargs="+", default=["john", "mary"])
    parser.add_argument("--question", default="How does MCDB plan to borrow in 2027?")
    parser.add_argument("-k", type=int, default=6)
    args = parser.parse_args()

    settings = get_settings()
    try:
        layer = AuthorizationLayer.from_keycloak(
            settings.keycloak_config(),
            settings.entitlements.token_lifetime_seconds,
            settings.entitlements.cache_max_users,
            settings.audit.path,
        )
    except (ConfigurationError, EntitlementLookupFailed) as error:
        print(f"cannot start: {error}")
        return 1
    store = Chroma(
        collection_name=settings.vector_store.collection_name,
        persist_directory=str(settings.vector_store.path),
        embedding_function=OllamaEmbeddings(
            model=settings.embedding_model.name, base_url=settings.embedding_model.host
        ),
    )
    if not store.get(limit=1)["ids"]:
        print("The vector store is empty: ingest documents through the admin screen first.")
        layer.close()
        return 1

    print(f"Question: {args.question}\n")
    try:
        for username in args.users:
            subject = layer.subject_of(username)
            if subject is None:
                print(f"{username}: no such user in realm {settings.keycloak.realm}")
                continue
            retriever = ScopedRetriever(layer=layer, vectorstore=store, subject=subject, k=args.k)
            chain = retriever | RunnableLambda(sources)
            token = layer.scope_for_subject(subject)
            print(f"{username}: {len(token.grants)} grants, filter {layer.read_filter(token).kind}")
            for name in chain.invoke(args.question) or ["(nothing in scope)"]:
                print(f"  {name}")
    except EntitlementLookupFailed as error:
        print(f"Keycloak could not be read: {error}")
        return 1
    finally:
        layer.close()
    print(f"\nEach read is in the decision log: {layer.log.path or 'console only'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
