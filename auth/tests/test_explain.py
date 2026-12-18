"""Explanations come from the same rules as the decisions, and say which permission decided."""

from conformance.test_chroma_filter import DOCUMENTS, NAMED_TOKENS, random_tokens
from conftest import ATTRIBUTES, grant, tags, token

from auth.grants import ANY, Grant, authorise, explain, why_not, why_not_write

KE_ENERGY = tags(("KE", "ENERGY"))


def named(provenance: str, actions: str = "display", **conditions) -> Grant:
    return grant(actions, **conditions).model_copy(update={"provenance": provenance})


def test_display_explanation_agrees_with_the_filter_semantics():
    for scope in [*NAMED_TOKENS.values(), *random_tokens(seed=11, how_many=100)]:
        for document in DOCUMENTS.values():
            explanation = explain("PERSON", scope.grants, "display", document, ATTRIBUTES)
            reaching = [g for g in scope.grants if why_not(g, document, ATTRIBUTES) is None]
            assert explanation.allowed == bool(reaching)
            assert len(explanation.via) + len(explanation.refused) == len(scope.grants)


def test_write_explanation_agrees_with_authorise():
    for scope in random_tokens(seed=12, how_many=100):
        for document in DOCUMENTS.values():
            for action in ("create", "change", "delete"):
                explanation = explain("PERSON", scope.grants, action, document, ATTRIBUTES)
                decision = authorise(scope.grants, action, document, ATTRIBUTES)
                assert explanation.allowed == decision.allowed
                assert explanation.allowed == any(
                    why_not_write(g, action, document, ATTRIBUTES) is None for g in scope.grants
                )


def test_explanation_names_the_permission_and_the_combinations():
    scope = token(
        named("ENERGY_READER.authorization_1", country="KE", sector="ENERGY"),
        named("WATER_READER.authorization_1", country="TZ", sector="WATER"),
    )
    explanation = explain("PERSON", scope.grants, "display", tags(("TZ", "ENERGY")), ATTRIBUTES)
    assert not explanation.allowed
    reasons = dict(explanation.refused)
    assert reasons["ENERGY_READER.authorization_1"] == (
        "it covers none of the document's combinations (country TZ, sector ENERGY); "
        "it grants country KE, sector ENERGY"
    )


def test_reasons_for_unusable_and_write_only_grants():
    assert why_not(grant("change", country=ANY, sector=ANY), KE_ENERGY, ATTRIBUTES) == (
        "it does not allow display"
    )
    assert why_not(grant(country="KE"), KE_ENERGY, ATTRIBUTES) == (
        "it is unusable: it does not state sector"
    )


def test_allowed_explanation_lists_each_permission_with_what_it_covers():
    scope = token(
        named("A.authorization_1", country="KE", sector=ANY),
        named("B.authorization_1", country=ANY, sector="WATER"),
    )
    document = tags(("KE", "ENERGY"), ("TZ", "WATER"))
    explanation = explain("PERSON", scope.grants, "display", document, ATTRIBUTES)
    assert explanation.allowed
    assert explanation.via == ["A.authorization_1", "B.authorization_1"]
    assert explanation.covers == {
        "A.authorization_1": [{"country": "KE", "sector": "ENERGY"}],
        "B.authorization_1": [{"country": "TZ", "sector": "WATER"}],
    }
    assert explanation.tags == document


def test_no_roles_says_so():
    explanation = explain("PERSON", [], "display", KE_ENERGY, ATTRIBUTES)
    assert not explanation.allowed
    assert explanation.reason == "this person holds no roles"


def test_write_reason_names_the_uncovered_combination():
    scope = token(named("ADMIN.authorization_1", "change", country="KE", sector="ENERGY"))
    document = tags(("KE", "ENERGY"), ("KE", "WATER"))
    explanation = explain("PERSON", scope.grants, "change", document, ATTRIBUTES)
    assert dict(explanation.refused)["ADMIN.authorization_1"] == (
        "it does not cover (country KE, sector WATER)"
    )
