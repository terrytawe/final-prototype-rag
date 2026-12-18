"""A store filter conforms when the store returns exactly what `reaches` admits, for any token."""

import json
import random
from itertools import combinations, product

import pytest
from conftest import ATTRIBUTES, grant, tags, token

from auth.grants import ANY, Attributes, Grant, reaches
from auth.scope_token import ScopeToken
from auth.store_filter import (
    COMBINATIONS_KEY,
    build_filter,
    combinations_from_metadata,
    document_metadata,
)

PAIRS = list(product(ATTRIBUTES.allowed["country"], ATTRIBUTES.allowed["sector"]))

# Every document of one combination, and every document of two.
DOCUMENTS = {
    f"doc-{n}": tags(*chosen)
    for n, chosen in enumerate(
        [(pair,) for pair in PAIRS] + list(combinations(PAIRS, 2)),
    )
}

NAMED_TOKENS = {
    "no grants": token(),
    "pooling trap": token(
        grant(country="KE", sector="ENERGY"),
        grant(country="TZ", sector="WATER"),
    ),
    "any sector": token(grant(country="KE", sector=ANY)),
    "everything": token(grant(country=ANY, sector=ANY)),
    "every value listed": token(grant(country=["KE", "TZ", "UG"], sector=ANY)),
    "write only": token(grant("create change", country=ANY, sector=ANY)),
    "missing field": token(grant(country="KE")),
    "unknown attribute": token(grant(country="KE", sector="ENERGY", plant="9")),
    "mixed wildcard": token(grant(country=["KE", ANY], sector="ENERGY")),
    "one good among bad": token(grant(country="KE"), grant(country="TZ", sector="WATER")),
    "duplicate grants": token(
        grant(country="KE", sector="ENERGY"),
        grant(country="KE", sector="ENERGY"),
    ),
}


def random_tokens(seed: int, how_many: int) -> list[ScopeToken]:
    choices = {
        "country": [["KE"], ["TZ"], ["KE", "TZ"], ["UG"], [ANY]],
        "sector": [["ENERGY"], ["WATER"], ["ENERGY", "WATER"], ["TRANSPORT"], [ANY]],
    }
    rng = random.Random(seed)
    tokens = []
    for _ in range(how_many):
        grants = [
            Grant(
                conditions={name: rng.choice(options) for name, options in choices.items()},
                actions=rng.choice([["display"], ["display", "change"], ["change"]]),
            )
            for _ in range(rng.randint(1, 3))
        ]
        tokens.append(token(*grants))
    return tokens


def index(collection, documents: dict[str, list[dict[str, str]]], attributes=ATTRIBUTES) -> None:
    collection.add(
        ids=list(documents),
        embeddings=[[1.0, float(n)] for n in range(len(documents))],
        metadatas=[
            document_metadata(document, attributes) | {"document_name": name}
            for name, document in documents.items()
        ],
    )


def returned(
    collection, scope: ScopeToken, filter_builder=build_filter, attributes=ATTRIBUTES
) -> set[str]:
    outcome = filter_builder(scope, attributes)
    if outcome.kind == "nothing":
        return set()
    return set(collection.get(where=outcome.where, include=[])["ids"])


def expected(scope: ScopeToken, documents) -> set[str]:
    return {
        name
        for name, document in documents.items()
        if any(reaches(g, document, ATTRIBUTES) for g in scope.grants)
    }


@pytest.mark.parametrize("name", NAMED_TOKENS)
def test_named_token_matches_reference(collection, name):
    index(collection, DOCUMENTS)
    scope = NAMED_TOKENS[name]
    assert returned(collection, scope) == expected(scope, DOCUMENTS)


def test_random_tokens_match_reference(collection):
    index(collection, DOCUMENTS)
    for scope in random_tokens(seed=7, how_many=300):
        assert returned(collection, scope) == expected(scope, DOCUMENTS), scope.grants


def test_pooling_trap_never_reaches_a_mixed_combination(collection):
    index(collection, DOCUMENTS)
    reached = returned(collection, NAMED_TOKENS["pooling trap"])
    assert reached
    for name in reached:
        held = {(c["country"], c["sector"]) for c in DOCUMENTS[name]}
        assert held & {("KE", "ENERGY"), ("TZ", "WATER")}


def test_a_grant_over_every_combination_needs_no_filter():
    assert build_filter(NAMED_TOKENS["everything"], ATTRIBUTES).kind == "everything"
    assert build_filter(NAMED_TOKENS["every value listed"], ATTRIBUTES).kind == "everything"
    assert build_filter(NAMED_TOKENS["any sector"], ATTRIBUTES).kind == "restricted"


def test_unusable_or_write_only_tokens_reach_nothing():
    for name in ("no grants", "write only", "missing field", "unknown attribute", "mixed wildcard"):
        assert build_filter(NAMED_TOKENS[name], ATTRIBUTES).kind == "nothing", name


def test_values_that_look_alike_stay_distinct(collection):
    lookalikes = ("P-1234", "P 1234", "P_1234", "P%5F1234", "KE", "ke")
    attributes = Attributes(
        names=("country", "sector"),
        required=("country", "sector"),
        allowed={"country": lookalikes, "sector": ("ENERGY",)},
    )
    documents = {
        f"v{n}": [{"country": value, "sector": "ENERGY"}] for n, value in enumerate(lookalikes)
    }
    index(collection, documents, attributes)
    for n, value in enumerate(lookalikes):
        scope = token(grant(country=value, sector="ENERGY"))
        assert returned(collection, scope, attributes=attributes) == {f"v{n}"}


def test_suite_detects_a_filter_that_pools_values(collection):
    def pooled(scope, attributes):
        merged: dict[str, set[str]] = {}
        for g in scope.grants:
            for attribute, values in g.conditions.items():
                merged.setdefault(attribute, set()).update(values)
        pooled_token = token(
            Grant(conditions={k: sorted(v) for k, v in merged.items()}, actions=["display"])
        )
        return build_filter(pooled_token, attributes)

    index(collection, DOCUMENTS)
    scope = NAMED_TOKENS["pooling trap"]
    assert returned(collection, scope, pooled) != expected(scope, DOCUMENTS)


def test_stored_combinations_read_back_exactly():
    for document in DOCUMENTS.values():
        stored = document_metadata(document, ATTRIBUTES)
        assert combinations_from_metadata(stored, ATTRIBUTES) == sorted(
            document, key=lambda c: (c["country"], c["sector"])
        )


def test_metadata_is_one_flag_per_combination_and_a_json_copy():
    stored = document_metadata(tags(("TZ", "WATER"), ("KE", "ENERGY")), ATTRIBUTES)
    assert stored == {
        "access_KE_ENERGY": True,
        "access_TZ_WATER": True,
        COMBINATIONS_KEY: json.dumps(tags(("KE", "ENERGY"), ("TZ", "WATER"))),
    }


@pytest.mark.parametrize(
    "tamper",
    [
        lambda m: m | {"access_UG_ENERGY": True},
        lambda m: {k: v for k, v in m.items() if k != "access_KE_ENERGY"},
        lambda m: m | {COMBINATIONS_KEY: json.dumps(tags(("UG", "WATER")))},
        lambda m: m | {COMBINATIONS_KEY: "not json"},
        lambda m: {k: v for k, v in m.items() if k != COMBINATIONS_KEY},
        lambda m: {"v:country:KE": True, "v:sector:ENERGY": True, "c:country": True},
    ],
    ids=["extra flag", "missing flag", "json differs", "bad json", "no json", "old record"],
)
def test_records_whose_flags_and_combinations_disagree_carry_none(tamper):
    stored = tamper(document_metadata(tags(("KE", "ENERGY")), ATTRIBUTES))
    assert combinations_from_metadata(stored, ATTRIBUTES) == []
    reader = grant(country=ANY, sector=ANY)
    assert not reaches(reader, combinations_from_metadata(stored, ATTRIBUTES), ATTRIBUTES)
