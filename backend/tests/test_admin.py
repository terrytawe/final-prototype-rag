"""End to end: an admin ingests a document tagged with what roles grant; only holders read it."""

import json
import time

import chromadb
import pytest
from conftest import bearer, realm_layer, write_env
from fastapi.testclient import TestClient

from scope.admin.catalogue import DocumentCatalogue
from scope.admin.jobs import IndexingJob
from scope.main import app
from scope.retrieval import DocumentSearch
from scope.settings import load_settings

HR_2 = [{"area": "hr", "level": "2"}]
IT_2 = [{"area": "it", "level": "2"}]
IT_2_AND_HR_3 = [{"area": "it", "level": "2"}, {"area": "hr", "level": "3"}]


class FakeEmbedder:
    def embed(self, texts):
        return [[1.0, 0.5] for _ in texts]

    def embed_one(self, text):
        return [1.0, 0.5]


class Answers:
    def answer(self, question, passages, counts):
        return "answered" if passages else "nothing"


@pytest.fixture
def setup(tmp_path):
    write_env(tmp_path)
    (tmp_path / "documents").mkdir()
    settings = load_settings(tmp_path)
    layer, entitlements = realm_layer(tmp_path / "decisions.jsonl")
    collection = chromadb.EphemeralClient().create_collection(
        f"admin-{tmp_path.name}", metadata={"hnsw:space": "cosine"}
    )
    embedder = FakeEmbedder()
    app.state.settings = settings
    app.state.auth = layer
    app.state.embedder = embedder
    app.state.search = DocumentSearch(collection, embedder, limit=5)
    app.state.answers = Answers()
    app.state.catalogue = DocumentCatalogue(settings, layer.attributes)
    app.state.indexing_job = IndexingJob(settings, collection, embedder, layer.attributes)
    return TestClient(app), entitlements, tmp_path


@pytest.fixture
def client(setup):
    return setup[0]


def wait_for_job(client):
    for _ in range(100):
        status = client.get("/admin/indexing-status", headers=bearer("james")).json()
        if status["state"] != "running":
            return status
        time.sleep(0.02)
    raise AssertionError("indexing job did not finish")


def sources_for(client, user):
    response = client.post("/ask", json={"question": "benefits"}, headers=bearer(user))
    assert response.status_code == 200
    return {source["document_name"] for source in response.json()["sources"]}


def upload(client, user, tags, name="benefits.md", text="Staff benefits are reviewed. " * 5):
    return client.post(
        "/admin/documents",
        headers=bearer(user),
        files={"file": (name, text.encode(), "text/markdown")},
        data={"tags": json.dumps(tags)},
    )


def ingest(client, user="james", tags=HR_2, name="benefits.md"):
    assert upload(client, user, tags, name).status_code == 202
    assert wait_for_job(client)["outcome"].startswith("indexed")


def logged(tmp_path):
    return [json.loads(line) for line in (tmp_path / "decisions.jsonl").read_text().splitlines()]


def test_admin_routes_need_a_valid_token(client):
    assert client.get("/admin/permissions").status_code == 401
    assert client.get("/admin/permissions", headers={"X-User": "james"}).status_code == 401


def test_the_vocabulary_comes_from_the_definition_role(client):
    body = client.get("/admin/vocabulary", headers=bearer("james")).json()
    assert body == [
        {
            "name": "area",
            "description": "",
            "required": True,
            "values": ["hr", "it", "finance", "operations"],
        },
        {"name": "level", "description": "", "required": True, "values": ["1", "2", "3"]},
    ]


def test_preview_shows_which_roles_and_people_will_read_the_document(client):
    body = client.post("/admin/preview", json={"tags": IT_2}, headers=bearer("james")).json()
    assert [role["name"] for role in body["roles"]] == [
        "document_administrator.authorization_1",
        "it_documents_engineer.authorization_1",
    ]
    assert body["readers"] == ["administrator", "bob", "james", "tiffany"]


def test_preview_says_which_combinations_each_role_covers(client):
    body = client.post(
        "/admin/preview", json={"tags": IT_2_AND_HR_3}, headers=bearer("james")
    ).json()
    covers = {role["name"]: role["covers"] for role in body["roles"]}
    assert covers["hr_documents_manager.authorization_1"] == [{"area": "hr", "level": "3"}]
    assert covers["it_documents_engineer.authorization_1"] == [{"area": "it", "level": "2"}]
    assert "john" not in body["readers"]


def test_preview_names_tag_problems_instead_of_roles(client):
    body = client.post(
        "/admin/preview", json={"tags": [{"level": "3"}]}, headers=bearer("james")
    ).json()
    assert body["roles"] == [] and any("has no area" in p for p in body["problems"])


def test_preview_is_503_when_keycloak_cannot_be_read(setup):
    client, entitlements, _ = setup
    client.get("/admin/permissions", headers=bearer("james"))  # james's token is now cached
    entitlements.down = True
    assert (
        client.post("/admin/preview", json={"tags": HR_2}, headers=bearer("james")).status_code
        == 503
    )


def test_ingested_document_is_read_only_by_holders_of_a_granting_role(client):
    ingest(client)
    assert sources_for(client, "john") == {"uploads/benefits.md"}
    assert sources_for(client, "diana") == {"uploads/benefits.md"}
    assert sources_for(client, "bob") == set()
    assert sources_for(client, "mary") == set()


def test_johns_two_roles_never_pool_into_it_level_2(client):
    ingest(client, tags=IT_2, name="it-design.md")
    ingest(client, tags=[{"area": "it", "level": "1"}], name="it-guide.md")
    assert sources_for(client, "john") == {"uploads/it-guide.md"}
    assert sources_for(client, "bob") == {"uploads/it-design.md", "uploads/it-guide.md"}


def test_retagging_changes_who_can_read_it(client):
    ingest(client)
    response = client.put(
        "/admin/documents/uploads/benefits.md/tags", json={"tags": IT_2}, headers=bearer("james")
    )
    assert response.status_code == 202
    wait_for_job(client)
    assert sources_for(client, "bob") == {"uploads/benefits.md"}
    assert sources_for(client, "john") == set()


def test_deleting_removes_it_for_everyone(client):
    ingest(client)
    response = client.delete("/admin/documents/uploads/benefits.md", headers=bearer("james"))
    assert response.status_code == 202
    wait_for_job(client)
    assert sources_for(client, "john") == set()
    assert client.get("/admin/documents", headers=bearer("james")).json() == []


def test_users_without_admin_permissions_cannot_ingest(client):
    assert upload(client, "john", HR_2).status_code == 403
    assert client.get("/admin/permissions", headers=bearer("john")).json() == {
        "create": False,
        "change": False,
        "delete": False,
        "reset": False,
    }


def test_a_writer_is_held_to_the_values_one_role_grants(client):
    assert upload(client, "diana", [{"area": "hr", "level": "3"}]).status_code == 403
    assert upload(client, "diana", HR_2).status_code == 202
    wait_for_job(client)
    assert client.get("/admin/permissions", headers=bearer("diana")).json() == {
        "create": True,
        "change": True,
        "delete": False,
        "reset": False,
    }


def test_a_combination_document_is_read_only_through_a_complete_combination(client):
    ingest(client, tags=IT_2_AND_HR_3)
    assert sources_for(client, "bob") == {"uploads/benefits.md"}
    assert sources_for(client, "diana") == {"uploads/benefits.md"}
    assert sources_for(client, "james") == {"uploads/benefits.md"}
    # john's hr 1-2 and it 1 grants each miss both combinations.
    assert sources_for(client, "john") == set()
    no_roles = client.post("/ask", json={"question": "benefits"}, headers=bearer("terry"))
    assert no_roles.status_code == 403
    [entry] = client.get("/admin/documents", headers=bearer("james")).json()
    assert entry["tags"] == [{"area": "hr", "level": "3"}, {"area": "it", "level": "2"}]


def test_james_retags_a_combination_document_and_diana_may_not(client):
    ingest(client, tags=IT_2_AND_HR_3)
    path = "/admin/documents/uploads/benefits.md/tags"
    assert client.put(path, json={"tags": HR_2}, headers=bearer("diana")).status_code == 403
    assert client.put(path, json={"tags": HR_2}, headers=bearer("james")).status_code == 202
    wait_for_job(client)
    assert sources_for(client, "john") == {"uploads/benefits.md"}
    assert sources_for(client, "bob") == set()


def test_writing_needs_one_role_covering_every_combination(client):
    both = [{"area": "hr", "level": "1"}, {"area": "it", "level": "1"}]
    response = upload(client, "diana", both)
    assert response.status_code == 403
    assert "(area it, level 1)" in response.json()["detail"]
    assert upload(client, "diana", HR_2).status_code == 202


def test_the_indexed_passages_carry_one_flag_per_combination(client):
    ingest(client, tags=IT_2_AND_HR_3)
    [metadata] = app.state.search.collection.get(include=["metadatas"], limit=1)["metadatas"]
    assert metadata["access_hr_3"] is True and metadata["access_it_2"] is True
    assert json.loads(metadata["access_combinations"]) == [
        {"area": "hr", "level": "3"},
        {"area": "it", "level": "2"},
    ]
    assert not any(key.startswith("v:") for key in metadata)


@pytest.mark.parametrize(
    ("tags", "problem"),
    [
        ({"area": "hr", "level": "2"}, "tags must be a list of combinations"),
        ([], "at least one combination"),
        ([{"area": "hr"}], "has no level"),
        ([{"area": "hr", "level": "2", "owner": "x"}], "unknown fields owner"),
        ([{"area": "hr", "level": "2"}, {"area": "hr", "level": "2"}], "listed more than once"),
    ],
)
def test_invalid_tags_are_refused_with_the_reason(client, tags, problem):
    response = upload(client, "james", tags)
    assert response.status_code == 400 and problem in response.json()["detail"]


def test_values_not_in_the_definition_are_refused_before_anything_is_written(client):
    response = upload(client, "james", [{"area": "legal", "level": "2"}])
    assert response.status_code == 400 and "not in the defined list" in response.json()["detail"]
    assert client.get("/admin/documents", headers=bearer("james")).json() == []


def test_admins_see_only_documents_they_may_manage(client):
    ingest(client, tags=[{"area": "hr", "level": "3"}])
    listed = client.get("/admin/documents", headers=bearer("james")).json()
    assert [entry["name"] for entry in listed] == ["uploads/benefits.md"]
    assert client.get("/admin/documents", headers=bearer("diana")).json() == []
    response = client.delete("/admin/documents/uploads/benefits.md", headers=bearer("diana"))
    assert response.status_code == 403


def test_reset_removes_every_document_passage_and_file(setup):
    client, _, tmp_path = setup
    ingest(client)
    assert client.get("/admin/permissions", headers=bearer("james")).json()["reset"] is True
    assert client.post("/admin/reset", headers=bearer("james")).status_code == 202
    status = wait_for_job(client)
    assert status["action"] == "reset" and status["outcome"].startswith("removed 1 documents")
    assert client.get("/admin/documents", headers=bearer("james")).json() == []
    assert app.state.search.collection.count() == 0
    assert list((tmp_path / "documents" / "uploads").iterdir()) == []
    assert sources_for(client, "john") == set()


def test_reset_clears_documents_with_outdated_tags_and_a_broken_manifest(setup):
    client, _, tmp_path = setup
    uploads = tmp_path / "documents" / "uploads"
    uploads.mkdir(parents=True)
    (uploads / "old.md").write_text("Tagged before area existed.")
    manifest = tmp_path / "manifests" / "admin-uploads.json"
    manifest.parent.mkdir()
    manifest.write_text("{ not json")
    app.state.search.collection.add(
        ids=["old-1"],
        embeddings=[[1.0, 0.5]],
        documents=["Tagged before area existed."],
        metadatas=[{"document_name": "uploads/old.md", "v:level:3": True}],
    )
    # Deleting that document one by one is refused: its tags no longer fit the definition.
    assert client.post("/admin/reset", headers=bearer("james")).status_code == 202
    status = wait_for_job(client)
    assert status["state"] == "finished", status
    assert status["outcome"] == "removed 1 documents, 1 passages"
    assert app.state.search.collection.count() == 0
    assert list(uploads.iterdir()) == []
    assert json.loads(manifest.read_text()) == {"documents": []}


def test_reset_is_logged_with_who_and_what(setup):
    client, _, tmp_path = setup
    ingest(client)
    client.post("/admin/reset", headers=bearer("james"))
    wait_for_job(client)
    decision = next(e for e in logged(tmp_path) if e.get("action") == "reset")
    assert (decision["user"], decision["allowed"]) == ("james", True)
    assert decision["via"] == ["document_administrator.authorization_1"]
    done = next(e for e in logged(tmp_path) if e["kind"] == "reset")
    assert (done["user"], done["documents"]) == ("james", 1)
    assert done["passages"] >= 1


@pytest.mark.parametrize("user", ["diana", "john"])
def test_reset_needs_delete_over_every_value_and_changes_nothing_when_refused(setup, user):
    client, _, tmp_path = setup
    ingest(client)
    response = client.post("/admin/reset", headers=bearer(user))
    assert response.status_code == 403
    assert sources_for(client, "john") == {"uploads/benefits.md"}
    if user == "diana":
        refused = [e for e in logged(tmp_path) if e.get("action") == "reset"]
        assert refused[-1]["allowed"] is False


def test_ingestion_works_again_after_a_reset(client):
    ingest(client)
    client.post("/admin/reset", headers=bearer("james"))
    wait_for_job(client)
    ingest(client)
    assert sources_for(client, "john") == {"uploads/benefits.md"}


def explain(client, caller, reader, document="uploads/benefits.md"):
    return client.get(
        "/admin/explain", params={"user": reader, "document": document}, headers=bearer(caller)
    )


def test_explain_names_the_permission_that_decides(client):
    ingest(client, tags=[{"area": "hr", "level": "3"}])
    diana = explain(client, "james", "diana").json()
    assert diana["allowed"] and diana["via"] == ["hr_documents_manager.authorization_1"]
    john = explain(client, "james", "John").json()
    assert not john["allowed"] and john["user"] == "john"
    assert dict(john["refused"])["hr_documents_reader.authorization_1"] == (
        "it covers none of the document's combinations (area hr, level 3); "
        "it grants area hr, level 1 | 2"
    )
    assert diana["covers"] == {
        "hr_documents_manager.authorization_1": [{"area": "hr", "level": "3"}]
    }
    assert diana["tags"] == [{"area": "hr", "level": "3"}]


def test_old_format_entries_are_held_back_but_james_can_delete_them(setup):
    client, _, tmp_path = setup
    uploads = tmp_path / "documents" / "uploads"
    uploads.mkdir(parents=True)
    (uploads / "old.md").write_text("Tagged in the old format.")
    manifest = tmp_path / "manifests" / "admin-uploads.json"
    manifest.parent.mkdir()
    old = {"file": "uploads/old.md", "tags": {"area": ["finance"], "level": ["2"]}}
    manifest.write_text(json.dumps({"documents": [old]}))
    [entry] = client.get("/admin/documents", headers=bearer("james")).json()
    assert entry["tags"] == [] and "list of combinations" in entry["problem"]
    assert client.get("/admin/documents", headers=bearer("diana")).json() == []
    assert sources_for(client, "mary") == set()
    response = client.delete("/admin/documents/uploads/old.md", headers=bearer("james"))
    assert response.status_code == 202
    wait_for_job(client)
    assert client.get("/admin/documents", headers=bearer("james")).json() == []


def test_explain_is_scoped_like_the_document_list(client):
    ingest(client, tags=[{"area": "hr", "level": "3"}])
    assert explain(client, "diana", "john").status_code == 404
    assert explain(client, "john", "john").status_code == 403
    assert explain(client, "james", "john", "uploads/missing.md").status_code == 404
    assert explain(client, "james", "nobody").status_code == 404


def test_refresh_makes_a_withdrawn_role_stop_working_at_once(setup):
    client, entitlements, _ = setup
    ingest(client)
    assert sources_for(client, "john") == {"uploads/benefits.md"}
    entitlements.holdings["john"] = []
    assert sources_for(client, "john") == {"uploads/benefits.md"}  # token still cached

    response = client.post(
        "/admin/refresh-permissions", json={"user": "John"}, headers=bearer("james")
    )
    assert response.json() == {"user": "John", "tokens_dropped": 1}
    assert client.post("/ask", json={"question": "q"}, headers=bearer("john")).status_code == 403


def test_admins_get_usernames_for_suggestions(setup):
    client, entitlements, _ = setup
    names = client.get("/admin/users", headers=bearer("james")).json()
    assert names == sorted(entitlements.holdings)
    assert client.get("/admin/users", headers=bearer("john")).status_code == 403
    entitlements.down = True
    assert client.get("/admin/users", headers=bearer("james")).status_code == 503


def test_refresh_everyone_and_who_may_refresh(client):
    sources_for(client, "john")
    everyone = client.post("/admin/refresh-permissions", headers=bearer("james"))
    assert everyone.json()["user"] == "*" and everyone.json()["tokens_dropped"] >= 1
    assert client.post("/admin/refresh-permissions", headers=bearer("john")).status_code == 403
    unknown = client.post(
        "/admin/refresh-permissions", json={"user": "nobody"}, headers=bearer("james")
    )
    assert unknown.status_code == 404


def test_decisions_are_logged(setup):
    client, _, tmp_path = setup
    ingest(client)
    sources_for(client, "john")
    entries = logged(tmp_path)
    write = next(e for e in entries if e["kind"] == "write")
    assert (write["user"], write["action"], write["allowed"]) == ("james", "create", True)
    read = next(e for e in entries if e["kind"] == "read")
    assert read["user"] == "john"
    assert read["passages"][0]["via"] == ["hr_documents_reader.authorization_1"]
