"""Tags are complete combinations: validated against the definition, canonical, never ambiguous."""

import pytest
from conftest import ATTRIBUTES, tags

from auth.grants import Attributes, InvalidTags, check_tags
from auth.store_filter import combination_key


def problems(raw) -> list[str]:
    with pytest.raises(InvalidTags) as error:
        check_tags(raw, ATTRIBUTES)
    return error.value.problems


def test_valid_combinations_come_back_sorted_with_fields_in_definition_order():
    raw = [{"sector": "WATER", "country": " TZ "}, {"country": "KE", "sector": "ENERGY"}]
    checked = check_tags(raw, ATTRIBUTES)
    assert checked == tags(("KE", "ENERGY"), ("TZ", "WATER"))
    assert [list(combination) for combination in checked] == [["country", "sector"]] * 2


def test_field_order_follows_the_definition_not_the_alphabet():
    reversed_order = Attributes(
        names=("sector", "country"),
        required=("sector", "country"),
        allowed=ATTRIBUTES.allowed,
    )
    (checked,) = check_tags([{"country": "KE", "sector": "WATER"}], reversed_order)
    assert list(checked) == ["sector", "country"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"country": "KE", "sector": "ENERGY"}, "tags must be a list of combinations"),
        ([], "tags must list at least one combination"),
        (["KE"], "combination 1 is not an object"),
        ([{"country": "KE"}], "combination 1 has no sector"),
        (
            [{"country": "KE", "sector": "ENERGY", "project": "P-1"}],
            "combination 1 has unknown fields project",
        ),
        ([{"country": "UK", "sector": "ENERGY"}], "country 'UK' is not in the defined list"),
        ([{"country": ["KE", "TZ"], "sector": "ENERGY"}], "combination 1 needs one country value"),
        ([{"country": " ", "sector": "ENERGY"}], "combination 1 needs one country value"),
        ([{"country": "*", "sector": "ENERGY"}], "'*' is not a document tag value"),
        (
            tags(("KE", "ENERGY"), ("KE", "ENERGY")),
            "(country KE, sector ENERGY) is listed more than once",
        ),
    ],
    ids=[
        "not a list",
        "empty",
        "not an object",
        "missing field",
        "extra field",
        "undefined value",
        "several values",
        "blank value",
        "wildcard",
        "duplicate",
    ],
)
def test_invalid_tags_are_refused_with_the_reason(raw, expected):
    assert any(problem.startswith(expected) for problem in problems(raw)), problems(raw)


def test_every_problem_is_named_at_once():
    found = problems([{"country": "UK", "sector": "ENERGY"}, {"country": "KE"}])
    assert len(found) == 2


def test_keys_are_escaped_so_combinations_never_share_one():
    assert combination_key(("it", "2")) == "access_it_2"
    assert combination_key(("a_b", "c")) != combination_key(("a", "b_c"))
    assert combination_key(("a%5Fb", "c")) != combination_key(("a_b", "c"))
