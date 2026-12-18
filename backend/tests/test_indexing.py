"""Indexing: manifest checks, file reading, chunking and re-indexing."""

import json
from email.message import EmailMessage

import pytest
from auth.store_filter import COMBINATIONS_KEY, combination_key
from conftest import ATTRIBUTES, write_env
from docx import Document as WordDocument

from scope.indexing import (
    Document,
    HeldBack,
    IndexingError,
    check_entry,
    index_manifest,
    main,
    purge,
    read_text,
    split_into_passages,
)
from scope.retrieval import EmbeddingFailed
from scope.settings import load_settings


class FakeEmbedder:
    def __init__(self):
        self.failing = False

    def embed(self, texts):
        if self.failing:
            raise EmbeddingFailed("down")
        return [[1.0, float(len(text))] for text in texts]


@pytest.fixture
def project(tmp_path):
    write_env(tmp_path, CHUNK_SIZE="40", CHUNK_OVERLAP="5")
    (tmp_path / "documents").mkdir()
    return tmp_path


def write(project, name, text):
    (project / "documents" / name).write_text(text)


def run(project, collection, embedder, *entries):
    manifest = project / "manifest.json"
    manifest.write_text(json.dumps({"documents": list(entries)}))
    return index_manifest(load_settings(project), ATTRIBUTES, manifest, collection, embedder)


def entry(file, *pairs):
    return {"file": file, "tags": [{"country": c, "sector": s} for c, s in pairs]}


KE_ENERGY = ("KE", "ENERGY")


@pytest.mark.parametrize(
    "raw, reason",
    [
        ({"tags": []}, "no 'file'"),
        (entry("../outside.md", KE_ENERGY), "outside"),
        (entry("missing.md", KE_ENERGY), "no such file"),
        (entry("a.xlsx", KE_ENERGY), "not one of"),
        (entry("a.md"), "at least one combination"),
        ({"file": "a.md", "tags": [{"country": "KE"}]}, "has no sector"),
        (entry("a.md", ("*", "ENERGY")), "not a document tag value"),
        (entry("a.md", KE_ENERGY, KE_ENERGY), "listed more than once"),
        (
            {"file": "a.md", "tags": {"country": ["KE"], "sector": ["ENERGY"]}},
            "tags must be a list of combinations",
        ),
    ],
)
def test_incomplete_entries_are_held_back(project, raw, reason):
    write(project, "a.md", "text")
    write(project, "a.xlsx", "text")
    (project / "outside.md").write_text("text")
    result = check_entry(raw, (project / "documents").resolve(), ATTRIBUTES)
    assert isinstance(result, HeldBack) and reason in result.reason


def test_combinations_are_canonical_and_stored_as_flags_and_json(project):
    write(project, "a.md", "text")
    raw = [{"sector": "TRANSPORT", "country": "TZ"}, {"country": "KE", "sector": " ENERGY "}]
    document = check_entry(
        {"file": "a.md", "tags": raw}, (project / "documents").resolve(), ATTRIBUTES
    )
    assert isinstance(document, Document)
    assert document.tags == [
        {"country": "KE", "sector": "ENERGY"},
        {"country": "TZ", "sector": "TRANSPORT"},
    ]
    assert document.metadata(ATTRIBUTES) == {
        "access_KE_ENERGY": True,
        "access_TZ_TRANSPORT": True,
        COMBINATIONS_KEY: json.dumps(document.tags),
    }


def test_passages_overlap_and_prefer_sentence_breaks():
    text = "First sentence here. Second sentence follows it. Third one ends."
    passages = split_into_passages(text, size=30, overlap=5)
    assert passages[0] == "First sentence here."
    assert "".join(passages).replace(" ", "").startswith("Firstsentencehere.")
    assert split_into_passages("   ", 30, 5) == []


def ids_with(collection, key):
    return collection.get(where={key: {"$eq": True}}, include=[])["ids"]


def test_reindexing_unchanged_document_writes_nothing(project, collection):
    write(project, "a.md", "Some text for the document.")
    first = entry("a.md", KE_ENERGY)
    assert "indexed" in run(project, collection, FakeEmbedder(), first)[0]
    assert "unchanged" in run(project, collection, FakeEmbedder(), first)[0]


def test_retagging_removes_the_old_flags(project, collection):
    write(project, "a.md", "Some text for the document.")
    run(
        project,
        collection,
        FakeEmbedder(),
        entry("a.md", KE_ENERGY),
    )
    run(
        project,
        collection,
        FakeEmbedder(),
        entry("a.md", ("TZ", "ENERGY")),
    )
    assert ids_with(collection, combination_key(KE_ENERGY)) == []
    assert ids_with(collection, combination_key(("TZ", "ENERGY")))


def test_a_shorter_new_version_leaves_no_old_passages(project, collection):
    write(project, "a.md", "A long first version. " * 10)
    run(project, collection, FakeEmbedder(), entry("a.md", KE_ENERGY))
    write(project, "a.md", "Short.")
    run(project, collection, FakeEmbedder(), entry("a.md", KE_ENERGY))
    assert collection.count() == 1


def test_a_document_held_back_on_a_rerun_loses_its_passages(project, collection):
    write(project, "a.md", "Some text for the document.")
    run(
        project,
        collection,
        FakeEmbedder(),
        entry("a.md", KE_ENERGY),
    )
    incomplete = {"file": "a.md", "tags": [{"country": "KE"}]}
    report = run(project, collection, FakeEmbedder(), incomplete)
    assert "held back" in report[0] and collection.count() == 0


def test_an_embedding_failure_keeps_the_old_passages(project, collection):
    write(project, "a.md", "Some text for the document.")
    run(
        project,
        collection,
        FakeEmbedder(),
        entry("a.md", KE_ENERGY),
    )
    write(project, "a.md", "Changed text for the document.")
    embedder = FakeEmbedder()
    embedder.failing = True
    with pytest.raises(IndexingError):
        run(project, collection, embedder, entry("a.md", KE_ENERGY))
    assert collection.count() == 1


def test_a_broken_manifest_stops_the_run(project, collection):
    (project / "manifest.json").write_text("{}")
    with pytest.raises(IndexingError):
        index_manifest(
            load_settings(project),
            ATTRIBUTES,
            project / "manifest.json",
            collection,
            FakeEmbedder(),
        )


def test_word_documents_are_read_in_order_with_their_tables(tmp_path):
    document = WordDocument()
    document.add_heading("Appraisal summary", level=1)
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Project", "P-EN-0001"
    document.add_paragraph("The loan amount is USD 58 million.")
    document.save(tmp_path / "a.docx")
    text = read_text(tmp_path / "a.docx")
    assert (
        text.index("Appraisal summary") < text.index("Project | P-EN-0001") < text.index("USD 58")
    )


def test_emails_are_read_with_their_headers(tmp_path):
    message = EmailMessage()
    message["Subject"], message["From"] = "Quarterly report", "cfo@client.example"
    message.set_content("Throughput was 196,400 TEU.")
    (tmp_path / "a.eml").write_bytes(bytes(message))
    text = read_text(tmp_path / "a.eml")
    assert "Subject: Quarterly report" in text and "196,400 TEU" in text


def test_an_unreadable_file_is_held_back_and_the_run_continues(project, collection):
    write(project, "broken.docx", "not a zip archive")
    write(project, "a.md", "Some text for the document.")
    report = run(
        project,
        collection,
        FakeEmbedder(),
        entry("broken.docx", KE_ENERGY),
        entry("a.md", KE_ENERGY),
    )
    assert "held back" in report[0] and "indexed" in report[1]


def test_purge_removes_every_passage_and_keeps_the_collection(project, collection):
    write(project, "a.md", "A long first version. " * 10)
    write(project, "b.md", "Another document.")
    run(project, collection, FakeEmbedder(), entry("a.md", KE_ENERGY), entry("b.md", KE_ENERGY))
    stored = collection.count()
    assert stored > 1
    assert purge(collection) == stored and collection.count() == 0


def test_rebuild_purges_then_reindexes_and_keeps_files_and_manifest(
    project, collection, monkeypatch, capsys
):
    write(project, "a.md", "Some text for the document.")
    collection.add(ids=["stale"], embeddings=[[1.0, 0.0]], metadatas=[{"document_name": "gone"}])
    manifest = project / "manifest.json"
    manifest.write_text(json.dumps({"documents": [entry("a.md", KE_ENERGY)]}))
    before = manifest.read_bytes()

    class Layer:
        attributes = ATTRIBUTES

        def close(self):
            pass

    monkeypatch.setattr("scope.indexing.load_settings", lambda: load_settings(project))
    monkeypatch.setattr(
        "scope.indexing.AuthorizationLayer.from_keycloak", lambda *args, **kwargs: Layer()
    )
    monkeypatch.setattr("scope.indexing.open_collection", lambda settings: collection)
    monkeypatch.setattr("scope.indexing.Embedder.from_settings", lambda settings: FakeEmbedder())

    assert main([str(manifest), "--rebuild"]) == 0
    assert "purged 1 passages" in capsys.readouterr().out
    names = {m["document_name"] for m in collection.get(include=["metadatas"])["metadatas"]}
    assert names == {"a.md"}
    assert manifest.read_bytes() == before
    assert (project / "documents" / "a.md").is_file()
