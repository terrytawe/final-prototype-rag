"""The layer against a realm: scope from a token, propagation, failing closed, and its log."""

import json

import pytest
from keycloak_fake import subject

from auth import AuthorizationLayer, EntitlementLookupFailed, InvalidToken
from auth.store_filter import document_metadata

HR_2 = [{"area": "hr", "level": "2"}]
IT_2 = [{"area": "it", "level": "2"}]
# A document for two complete combinations; john's hr 1-2 and it 1 grants match neither.
IT_2_AND_HR_3 = [{"area": "hr", "level": "3"}, {"area": "it", "level": "2"}]


@pytest.fixture
def layer(realm, tmp_path):
    return realm.layer(tmp_path / "decisions.jsonl")


def logged(layer) -> list[dict]:
    if not layer.log.path.exists():
        return []
    return [json.loads(line) for line in layer.log.path.read_text().splitlines()]


def test_the_attributes_come_from_the_definition_role(layer):
    assert layer.attributes.names == ("area", "level")


def test_an_access_token_gives_its_holders_scope(realm, layer):
    token = layer.scope(realm.access_token("john"))
    assert token.user_id == subject("john") and token.username == "john"
    assert [g.provenance for g in token.grants] == [
        "hr_documents_reader.authorization_1",
        "it_documents_reader.authorization_1",
    ]
    assert layer.scope(realm.access_token("john")).source == "cache"


def test_johns_filter_keeps_his_grants_apart(realm, layer):
    outcome = layer.read_filter(layer.scope_for_subject(subject("john")))
    assert outcome.kind == "restricted"
    assert outcome.where == {
        "$or": [
            {"access_hr_1": {"$eq": True}},
            {"access_hr_2": {"$eq": True}},
            {"access_it_1": {"$eq": True}},
        ]
    }


def test_bob_filters_by_his_combinations_and_james_by_nothing(layer):
    bob = layer.read_filter(layer.scope_for_subject(subject("bob")))
    assert bob.where == {"$or": [{"access_it_1": {"$eq": True}}, {"access_it_2": {"$eq": True}}]}
    assert layer.read_filter(layer.scope_for_subject(subject("james"))).kind == "everything"
    assert layer.read_filter(layer.scope_for_subject(subject("terry"))).kind == "nothing"


def test_the_store_returns_a_combination_document_only_to_complete_matches(layer, collection):
    collection.add(
        ids=["both"],
        embeddings=[[1.0, 0.0]],
        metadatas=[document_metadata(IT_2_AND_HR_3, layer.attributes)],
    )

    def returned(username: str) -> set[str]:
        outcome = layer.read_filter(layer.scope_for_subject(subject(username)))
        if outcome.kind == "nothing":
            return set()
        return set(collection.get(where=outcome.where, include=[])["ids"])

    assert returned("bob") == {"both"}
    assert returned("diana") == {"both"}
    assert returned("james") == {"both"}
    assert returned("john") == set()
    assert returned("terry") == set()


def test_who_reads_a_combination_document_and_through_which_role(layer):
    token = layer.scope_for_subject
    metadata = document_metadata(IT_2_AND_HR_3, layer.attributes)
    assert layer.reached_by(token(subject("bob")), metadata) == [
        "it_documents_engineer.authorization_1"
    ]
    assert layer.reached_by(token(subject("diana")), metadata) == [
        "hr_documents_manager.authorization_1"
    ]
    assert layer.reached_by(token(subject("john")), metadata) == []
    assert layer.authorise(token(subject("james")), "change", IT_2_AND_HR_3).allowed
    assert not layer.authorise(token(subject("diana")), "change", IT_2_AND_HR_3).allowed


def test_an_invalid_token_never_reaches_the_admin_api(realm, layer):
    before = realm.calls["admin"]
    with pytest.raises(InvalidToken):
        layer.scope(realm.access_token("john", aud="account"))
    assert realm.calls["admin"] == before


def test_unknown_and_disabled_users_hold_nothing(realm, layer):
    assert layer.scope_for_subject("id-nobody").is_empty
    realm.disabled.add("bob")
    disabled = layer.scope_for_subject(subject("bob"))
    assert disabled.is_empty and disabled.username == "bob"


def test_read_and_admin_checks(layer):
    john, diana, james, terry = (
        layer.scope_for_subject(subject(u)) for u in ("john", "diana", "james", "terry")
    )
    assert layer.may_read(john) and not layer.may_administer(john)
    assert layer.actions_held(diana) == {"display", "create", "change"}
    assert layer.may_administer(james)
    assert not layer.may_read(terry) and not layer.may_administer(terry)


def test_keycloak_down_fails_closed_and_is_logged(realm, tmp_path):
    layer = realm.layer(tmp_path / "decisions.jsonl", lifetime_seconds=0)
    assert not layer.scope_for_subject(subject("john")).is_empty
    realm.down = True
    with pytest.raises(EntitlementLookupFailed):
        layer.scope_for_subject(subject("john"))
    assert logged(layer)[-1]["kind"] == "lookup_failed"


def test_a_malformed_role_fails_closed_instead_of_granting_less(realm, layer):
    realm.roles["hr_documents_reader.authorization_1"]["level"] = ["1, 7"]
    with pytest.raises(EntitlementLookupFailed, match="not defined"):
        layer.scope_for_subject(subject("john"))


def test_start_up_fails_without_a_readable_definition(realm):
    del realm.roles["authorization_object.document"]
    with pytest.raises(EntitlementLookupFailed, match="no role"):
        realm.layer()
    realm.down = True
    with pytest.raises(EntitlementLookupFailed):
        realm.layer()


def test_refresh_makes_a_change_in_keycloak_take_effect_at_once(realm, layer):
    john = subject("john")
    assert layer.may_read(layer.scope_for_subject(john))
    realm.memberships["john"] = []
    assert layer.may_read(layer.scope_for_subject(john))  # still cached
    assert layer.refresh(john, by="james") == 1
    assert not layer.may_read(layer.scope_for_subject(john))
    assert logged(layer)[-1] | {"at": None} == {
        "at": None,
        "kind": "refresh",
        "user": john,
        "by": "james",
        "tokens_dropped": 1,
    }


def test_refresh_everyone(layer):
    layer.scope_for_subject(subject("john"))
    layer.scope_for_subject(subject("mary"))
    assert layer.refresh() == 2


def test_usernames_are_the_enabled_users(realm, layer):
    realm.disabled.add("bob")
    names = layer.usernames()
    assert names == sorted(names) and "john" in names and "bob" not in names


def test_roles_list_authorization_roles_with_their_holders(layer):
    roles = {role.name: role for role in layer.roles()}
    assert "authorization_object.document" not in roles
    assert "hr_documents_reader" not in roles
    assert roles["it_documents_engineer.authorization_1"].holders == ["bob", "tiffany"]
    assert roles["document_administrator.authorization_1"].holders == ["administrator", "james"]


def test_readers_of_a_document(layer):
    assert [match.role.name for match in layer.readers_of(IT_2)] == [
        "document_administrator.authorization_1",
        "it_documents_engineer.authorization_1",
    ]


def test_readers_of_say_which_combinations_each_role_covers(layer):
    covers = {match.role.name: match.covers for match in layer.readers_of(IT_2_AND_HR_3)}
    assert covers == {
        "document_administrator.authorization_1": IT_2_AND_HR_3,
        "hr_documents_manager.authorization_1": [{"area": "hr", "level": "3"}],
        "it_documents_engineer.authorization_1": [{"area": "it", "level": "2"}],
    }


def test_only_an_administrator_over_every_value_may_reset(layer):
    james, diana = (layer.scope_for_subject(subject(u)) for u in ("james", "diana"))
    assert layer.may_reset(james) and not layer.may_reset(diana)
    assert layer.authorise_reset(james).allowed
    refused = layer.authorise_reset(diana)
    assert not refused.allowed and "any value" in refused.reason
    allowed, denied = logged(layer)
    assert allowed["action"] == "reset" and allowed["user"] == "james"
    assert allowed["via"] == ["document_administrator.authorization_1"]
    assert denied["allowed"] is False and denied["via"] == []


def test_a_finished_reset_is_logged(layer):
    james = layer.scope_for_subject(subject("james"))
    layer.record_reset(james, documents=5, passages=7)
    entry = logged(layer)[-1]
    assert entry["kind"] == "reset" and entry["user"] == "james"
    assert (entry["documents"], entry["passages"]) == (5, 7)


def test_admit_drops_and_logs_what_the_token_does_not_reach(layer):
    token = layer.scope_for_subject(subject("john"))
    records = [document_metadata(HR_2, layer.attributes), document_metadata(IT_2, layer.attributes)]
    kept, dropped = layer.admit(token, records, lambda metadata: metadata)
    assert kept == records[:1] and dropped == records[1:]
    entry = logged(layer)[-1]
    assert entry["kind"] == "violation" and entry["tags"] == [IT_2]


def test_admit_logs_nothing_when_every_record_is_reached(layer):
    token = layer.scope_for_subject(subject("john"))
    layer.admit(token, [document_metadata(HR_2, layer.attributes)], lambda metadata: metadata)
    assert logged(layer) == []


@pytest.mark.parametrize(
    ("answer", "cited"),
    [
        ("Budget is 4m [overview.pdf].", ["overview.pdf"]),
        ("Two [a.pdf, b.docx] and again [a.pdf].", ["a.pdf", "b.docx"]),
        ("From [notes from board.eml].", ["notes from board.eml"]),
        ("Plain [1], amounts [4.2m] and [sic] are not documents.", []),
    ],
)
def test_cited_documents(answer, cited):
    assert AuthorizationLayer.cited_documents(answer) == cited


def test_a_cited_file_name_matches_the_stored_name_with_its_folder(layer):
    answer = "About 17.3 million [mwenda-disbursement-report-october.pdf]."
    provided = ["documents/mwenda-disbursement-report-october.pdf"]
    assert layer.unprovided_citations(answer, provided) == []


@pytest.mark.parametrize(
    ("answer", "unknown"),
    [
        ("Approved 4.2m [1], ceiling 4.8m [2, 3].", []),
        ("Ceiling 4.8m [4].", ["passage 4"]),
        ("Year [2027] and [sic] are not passage numbers.", []),
    ],
)
def test_cited_passage_numbers_must_be_among_those_given(layer, answer, unknown):
    assert layer.unprovided_citations(answer, ["a.pdf", "b.pdf", "a.pdf"]) == unknown


def test_unprovided_citations_ignore_case(layer):
    answer = "Delay [Status.PDF]; penalties [contract.pdf]."
    assert layer.unprovided_citations(answer, ["status.pdf"]) == ["contract.pdf"]


def test_read_record_says_which_permission_let_each_passage_through(layer):
    token = layer.scope_for_subject(subject("john"))
    outcome = layer.read_filter(token)
    metadata = document_metadata(HR_2, layer.attributes)
    layer.record_read(token, outcome, [("p1", "a.pdf", metadata)], question="q")
    entry = logged(layer)[-1]
    assert entry["kind"] == "read" and entry["question"] == "q"
    assert entry["user"] == "john" and entry["subject"] == subject("john")
    assert entry["filter"]["kind"] == "restricted"
    assert entry["passages"] == [
        {"id": "p1", "document": "a.pdf", "via": ["hr_documents_reader.authorization_1"]}
    ]
    assert entry["citations"] == "ok"


def test_write_decisions_are_logged_unless_only_for_display(layer):
    token = layer.scope_for_subject(subject("diana"))
    assert layer.authorise(token, "create", HR_2).allowed
    assert not layer.authorise(token, "delete", HR_2, record=False).allowed
    entries = logged(layer)
    assert [e["kind"] for e in entries] == ["write"]
    assert entries[0]["action"] == "create" and entries[0]["allowed"] is True


def test_explain_uses_the_current_token_and_is_logged(layer):
    explanation = layer.explain(subject("john"), IT_2, by="james")
    assert not explanation.allowed and explanation.user == "john"
    assert {name for name, _ in explanation.refused} == {
        "hr_documents_reader.authorization_1",
        "it_documents_reader.authorization_1",
    }
    assert logged(layer)[-1]["kind"] == "explain"
    assert logged(layer)[-1]["tags"] == IT_2


def test_explain_shows_what_each_permission_covers(layer):
    explanation = layer.explain(subject("tiffany"), IT_2_AND_HR_3)
    assert explanation.allowed
    assert explanation.covers == {
        "it_documents_engineer.authorization_1": [{"area": "it", "level": "2"}]
    }
