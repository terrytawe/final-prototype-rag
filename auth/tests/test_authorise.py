"""Write decisions: one grant must cover every combination a document lists."""

from conftest import ATTRIBUTES, grant, tags

from auth.grants import ANY, Grant, authorise

DOC = tags(("KE", "ENERGY"))


def held(*grants: Grant) -> list[Grant]:
    return list(grants)


def test_one_covering_grant_allows_the_action():
    assert authorise(
        held(grant("change", country="KE", sector="ENERGY")), "change", DOC, ATTRIBUTES
    ).allowed


def test_display_grants_never_allow_writes():
    decision = authorise(held(grant("display", country=ANY, sector=ANY)), "change", DOC, ATTRIBUTES)
    assert not decision.allowed and decision.reason == "no permission allows change"


def test_values_are_never_pooled_across_grants():
    scope = held(
        grant("change", country="KE", sector="ENERGY"),
        grant("change", country="TZ", sector="WATER"),
    )
    decision = authorise(scope, "change", tags(("KE", "WATER")), ATTRIBUTES)
    assert not decision.allowed
    assert decision.reason == "not permitted to change documents for (country KE, sector WATER)"


def test_combinations_covered_by_different_grants_are_still_refused():
    scope = held(
        grant("change", country="KE", sector="ENERGY"),
        grant("change", country="TZ", sector="WATER"),
    )
    decision = authorise(scope, "change", tags(("KE", "ENERGY"), ("TZ", "WATER")), ATTRIBUTES)
    assert not decision.allowed
    assert decision.reason == "no single permission covers every combination"


def test_one_grant_covering_every_combination_allows_it():
    scope = held(grant("delete", country=["KE", "TZ"], sector=["ENERGY", "WATER"]))
    assert authorise(scope, "delete", tags(("KE", "ENERGY"), ("TZ", "WATER")), ATTRIBUTES).allowed


def test_every_combination_must_be_covered():
    scope = held(grant("delete", country="KE", sector="ENERGY"))
    decision = authorise(scope, "delete", tags(("KE", "ENERGY"), ("KE", "TRANSPORT")), ATTRIBUTES)
    assert decision.reason == "not permitted to delete documents for (country KE, sector TRANSPORT)"


def test_wildcard_covers_every_defined_value():
    assert authorise(
        held(grant("create", country="KE", sector=ANY)),
        "create",
        tags(("KE", "ENERGY"), ("KE", "WATER")),
        ATTRIBUTES,
    ).allowed


def test_a_document_without_usable_combinations_needs_a_grant_over_every_combination():
    old_format = {"country": ["KE"], "sector": ["ENERGY"]}
    for document in ([], old_format):
        assert authorise(
            held(grant("delete", country=ANY, sector=ANY)), "delete", document, ATTRIBUTES
        ).allowed
        decision = authorise(
            held(grant("delete", country="KE", sector=ANY)), "delete", document, ATTRIBUTES
        )
        assert decision.reason.startswith("the document lists no usable combinations")


def test_unusable_grants_do_not_apply():
    assert not authorise(held(grant("change", country="KE")), "change", DOC, ATTRIBUTES).allowed
