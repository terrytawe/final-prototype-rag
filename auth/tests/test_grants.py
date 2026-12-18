"""Roles become grants exactly as the realm states them: one per role, never merged, fail closed."""

import pytest
from keycloak_fake import DEFINITION, ROLES, FakeKeycloak

from auth.entitlements import EntitlementLookupFailed, KeycloakRole
from auth.grants import (
    DEFINITION_ROLE,
    authorise,
    covers_all,
    definition_from_role,
    grant_combinations,
    grant_from_role,
    grants_from_roles,
    reaches,
    split_values,
)

SPEC = definition_from_role(KeycloakRole(DEFINITION_ROLE, attributes=DEFINITION))
ATTRIBUTES = SPEC.attributes


def role(name: str, **attributes: str) -> KeycloakRole:
    return KeycloakRole(name, attributes={key: [value] for key, value in attributes.items()})


def grants_of(username: str):
    realm = FakeKeycloak()
    held = [KeycloakRole(name, attributes=ROLES[name]) for name in realm.effective_roles(username)]
    return grants_from_roles(held, SPEC)


def doc(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"area": area, "level": level} for area, level in pairs]


def readers(document: list[dict[str, str]]) -> set[str]:
    users = ("bob", "diana", "james", "john", "mary", "terry", "tiffany")
    return {u for u in users if any(reaches(g, document, ATTRIBUTES) for g in grants_of(u))}


def test_values_are_split_on_commas_and_trimmed():
    assert split_values(["hr, it,finance ,", " 1,2"]) == ["hr", "it", "finance", "1", "2"]


def test_the_definition_role_gives_the_attributes_and_activities():
    assert ATTRIBUTES.names == ("area", "level")
    assert ATTRIBUTES.required == ("area", "level")
    assert ATTRIBUTES.allowed == {
        "area": ("hr", "it", "finance", "operations"),
        "level": ("1", "2", "3"),
    }
    assert SPEC.actions == ("display", "create", "change", "delete")


@pytest.mark.parametrize(
    "change",
    [
        {"required": ["area, level, owner"]},
        {"activity": ["display, archive"]},
        {"level": []},
        {"fields": []},
        {"required": ["area"]},
    ],
    ids=["required not a field", "unknown activity", "no values", "no fields", "optional field"],
)
def test_a_malformed_definition_fails(change):
    with pytest.raises(EntitlementLookupFailed):
        definition_from_role(KeycloakRole(DEFINITION_ROLE, attributes=DEFINITION | change))


def test_the_definition_role_and_composites_grant_nothing():
    assert grant_from_role(KeycloakRole(DEFINITION_ROLE, attributes=DEFINITION), SPEC) is None
    assert grant_from_role(KeycloakRole("hr_documents_reader"), SPEC) is None


def test_a_role_becomes_one_grant_with_clean_values():
    grant = grant_from_role(
        role("r.authorization_1", object="document", area="hr", level="1, 2", activity="display"),
        SPEC,
    )
    assert grant.conditions == {"area": ["hr"], "level": ["1", "2"]}
    assert grant.actions == ["display"] and grant.provenance == "r.authorization_1"


def test_a_wildcard_activity_means_every_defined_activity():
    grant = grant_from_role(role("a", object="document", area="*", level="*", activity="*"), SPEC)
    assert grant.actions == list(SPEC.actions) and grant.conditions["area"] == ["*"]


@pytest.mark.parametrize(
    "attributes",
    [
        {"area": "hr", "level": "1", "activity": "display"},
        {"object": "invoice", "area": "hr", "level": "1", "activity": "display"},
        {"object": "document", "area": "hr", "level": "1", "activity": "display", "owner": "x"},
        {"object": "document", "area": "legal", "level": "1", "activity": "display"},
        {"object": "document", "area": "hr, *", "level": "1", "activity": "display"},
        {"object": "document", "level": "1", "activity": "display"},
        {"object": "document", "area": "hr", "level": "1", "activity": "archive"},
        {"object": "document", "area": "hr", "level": "1"},
        {"object": "document", "area": " , ", "level": "1", "activity": "display"},
    ],
    ids=[
        "no object",
        "other object",
        "unknown attribute",
        "undefined value",
        "wildcard mixed with values",
        "required attribute missing",
        "unknown activity",
        "no activity",
        "blank value",
    ],
)
def test_a_role_that_does_not_fit_the_definition_fails_closed(attributes):
    with pytest.raises(EntitlementLookupFailed):
        grant_from_role(role("bad.authorization_1", **attributes), SPEC)


def test_john_holds_two_separate_grants_never_merged():
    grants = grants_of("john")
    assert [g.provenance for g in grants] == [
        "hr_documents_reader.authorization_1",
        "it_documents_reader.authorization_1",
    ]
    assert [g.conditions for g in grants] == [
        {"area": ["hr"], "level": ["1", "2"]},
        {"area": ["it"], "level": ["1"]},
    ]


@pytest.mark.parametrize(
    ("area", "level", "readable"),
    [
        ("hr", "1", True),
        ("hr", "2", True),
        ("it", "1", True),
        ("it", "2", False),
        ("hr", "3", False),
        ("finance", "1", False),
    ],
)
def test_john_reads_only_what_one_grant_covers(area, level, readable):
    # Pooling hr|it with 1|2 would wrongly admit it 2; each grant is checked on its own.
    assert any(reaches(g, doc((area, level)), ATTRIBUTES) for g in grants_of("john")) is readable


def test_a_grant_expands_into_the_combinations_it_covers():
    hr_reader, it_reader = grants_of("john")
    assert grant_combinations(hr_reader, ATTRIBUTES) == {("hr", "1"), ("hr", "2")}
    assert grant_combinations(it_reader, ATTRIBUTES) == {("it", "1")}
    (administrator,) = grants_of("james")
    assert len(grant_combinations(administrator, ATTRIBUTES)) == 12


def test_a_document_for_it_2_and_hr_3_is_read_only_through_a_complete_combination():
    # Separate lists would be area {hr, it} and level {2, 3}, which john's hr 1-2 grant matches.
    assert readers(doc(("it", "2"), ("hr", "3"))) == {"bob", "diana", "james", "tiffany"}


def test_and_across_attributes_or_within_one():
    (grant,) = grants_of("bob")
    assert reaches(grant, doc(("it", "1")), ATTRIBUTES)
    assert reaches(grant, doc(("it", "2")), ATTRIBUTES)
    assert not reaches(grant, doc(("it", "3")), ATTRIBUTES)
    assert not reaches(grant, doc(("hr", "1")), ATTRIBUTES)


def test_tiffany_holds_both_groups_grants():
    assert {g.provenance for g in grants_of("tiffany")} == {
        "finance_documents_reader.authorization_1",
        "it_documents_engineer.authorization_1",
    }


def test_terry_holds_nothing():
    assert grants_of("terry") == []


def test_diana_may_change_hr_up_to_level_2_only():
    grants = grants_of("diana")
    assert authorise(grants, "change", doc(("hr", "2")), ATTRIBUTES).allowed
    refused = authorise(grants, "change", doc(("hr", "3")), ATTRIBUTES)
    assert refused.reason == "not permitted to change documents for (area hr, level 3)"
    assert not authorise(grants, "delete", doc(("hr", "1")), ATTRIBUTES).allowed
    assert not authorise(grants, "change", doc(("it", "2"), ("hr", "3")), ATTRIBUTES).allowed


def test_the_administrator_may_change_a_document_of_several_combinations():
    document = doc(("it", "2"), ("hr", "3"))
    assert authorise(grants_of("james"), "change", document, ATTRIBUTES).allowed


def test_the_administrator_covers_every_value():
    (grant,) = grants_of("james")
    for area in ATTRIBUTES.allowed["area"]:
        for level in ATTRIBUTES.allowed["level"]:
            assert reaches(grant, doc((area, level)), ATTRIBUTES)


def test_only_a_grant_over_every_value_may_delete_everything():
    assert any(covers_all(g, "delete", ATTRIBUTES) for g in grants_of("james"))
    for user in ("john", "diana", "tiffany", "terry"):
        assert not any(covers_all(g, "delete", ATTRIBUTES) for g in grants_of(user)), user
    listed = grant_from_role(
        role(
            "every.authorization_1",
            object="document",
            area="hr, it, finance, operations",
            level="1,2,3",
            activity="delete",
        ),
        SPEC,
    )
    assert covers_all(listed, "delete", ATTRIBUTES)
    assert not covers_all(listed, "change", ATTRIBUTES)
