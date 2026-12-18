"""The /ask and /health routes: sign-in, status codes, response fields and enforcement points."""

import pytest
from auth.store_filter import document_metadata
from conftest import DEFINITION, bearer, realm_layer, subject
from fastapi.testclient import TestClient

from scope.access import caller
from scope.main import MAX_QUESTION_CHARACTERS, app
from scope.retrieval import WITHHELD, Counts, Passage, SearchFailed

HR_1 = document_metadata([{"area": "hr", "level": "1"}], DEFINITION.attributes)
IT_2 = document_metadata([{"area": "it", "level": "2"}], DEFINITION.attributes)


class Search:
    failing = False

    def __init__(self):
        self.passages = [Passage("x.md", "p1", "text", 0.9, HR_1)]
        self.outcomes = []

    def search(self, outcome, question):
        if self.failing:
            raise SearchFailed("store down")
        self.outcomes.append(outcome)
        return list(self.passages), Counts(10, 4, len(self.passages))

    def count(self):
        return 10


class Answers:
    text = "An answer [x.md]."

    def answer(self, question, passages, counts):
        self.given = [p.document_name for p in passages]
        return self.text


@pytest.fixture
def keycloak():
    layer, entitlements = realm_layer()
    app.state.auth = layer
    app.state.search = Search()
    app.state.answers = Answers()
    app.state.embedder = type("E", (), {"embed_one": lambda self, text: [0.1]})()
    yield entitlements
    app.dependency_overrides.clear()


@pytest.fixture
def client(keycloak):
    return TestClient(app)


def signed_in_as(username):
    """Skip token verification: the caller is this user, scoped by the layer as usual."""
    app.dependency_overrides[caller] = lambda: app.state.auth.scope_for_subject(subject(username))


def ask(client, question="What were sales?", headers=None):
    return client.post("/ask", json={"question": question}, headers=headers or {})


def test_no_token_is_401_with_a_bearer_challenge(client):
    response = ask(client)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "headers",
    [
        {"Authorization": "Bearer forged"},
        {"Authorization": "Basic am9objpwYXNz"},
        {"X-User": "james"},
    ],
    ids=["invalid token", "not bearer", "old user header"],
)
def test_anything_but_a_valid_token_is_401(client, headers):
    assert ask(client, headers=headers).status_code == 401


def test_a_valid_token_is_answered_within_its_holders_scope(client):
    body = ask(client, headers=bearer("john")).json()
    assert body["answer"] == "An answer [x.md]."
    assert body["sources"][0]["document_name"] == "x.md"
    assert (body["total_passages"], body["passed_filter"], body["grants_held"]) == (10, 4, 2)
    assert app.state.search.outcomes[-1].kind == "restricted"


def test_keycloak_down_is_503_never_an_empty_scope(client, keycloak):
    keycloak.down = True
    response = ask(client, headers=bearer("john"))
    assert response.status_code == 503
    assert response.json()["detail"] == "could not establish your permissions"


def test_a_question_over_the_limit_is_422(client):
    signed_in_as("john")
    assert ask(client, "x" * MAX_QUESTION_CHARACTERS).status_code == 200
    assert ask(client, "x" * (MAX_QUESTION_CHARACTERS + 1)).status_code == 422
    assert ask(client, "").status_code == 422


def test_no_display_permission_is_403(client):
    signed_in_as("terry")
    assert ask(client).status_code == 403


def test_the_store_is_queried_with_the_layer_filter(client):
    signed_in_as("john")
    ask(client)
    assert app.state.search.outcomes[-1].kind == "restricted"
    signed_in_as("james")
    ask(client)
    assert app.state.search.outcomes[-1].kind == "everything"


def test_a_passage_the_filter_should_have_excluded_never_reaches_the_model(client):
    signed_in_as("john")
    app.state.search.passages.append(Passage("leak.md", "p2", "secret", 0.8, IT_2))
    body = ask(client).json()
    assert app.state.answers.given == ["x.md"]
    assert [s["document_name"] for s in body["sources"]] == ["x.md"]
    assert (body["removed_by_check"], body["sent_to_model"]) == (1, 1)


def test_an_answer_citing_a_document_it_was_not_given_is_withheld(client):
    signed_in_as("john")
    app.state.answers.text = "The yield is 8.35% [treasury-note-bond-placement.pdf]."
    body = ask(client).json()
    assert body["answer"] == WITHHELD
    assert body["citation_check"] == "withheld"


def test_answer_reports_when_its_scope_expires(client):
    signed_in_as("john")
    body = ask(client).json()
    assert body["citation_check"] == "ok" and body["scope_expires_at"]


def test_store_failure_is_503(client):
    signed_in_as("john")
    app.state.search.failing = True
    assert ask(client).status_code == 503


def test_health_names_states_without_error_details(client, keycloak):
    assert client.get("/health").json()["ready"] is True
    keycloak.down = True
    assert client.get("/health").json() == {
        "vector_store": "ok",
        "embedding_model": "ok",
        "entitlement_source": "unreachable",
        "ready": False,
    }
