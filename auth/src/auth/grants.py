"""Roles to grants, and what a grant allows on a document's tags.

A document is tagged with complete combinations, one value per field, such as
`[{"area": "it", "level": "2"}, {"area": "hr", "level": "3"}]`. A grant reaches a document when
one of the combinations it covers is one of the document's combinations, so values are never
combined across grants or across combinations.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import product
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from auth.entitlements import EntitlementLookupFailed, KeycloakRole

Action = Literal["display", "create", "change", "delete"]
ACTIONS: tuple[Action, ...] = ("display", "create", "change", "delete")

# A grant value list of exactly [ANY] matches every value of that attribute.
ANY = "*"

OBJECT = "document"
# The client role that defines the object's attributes; it carries attributes but grants nothing.
DEFINITION_ROLE = f"authorization_object.{OBJECT}"

# A document's tags: complete combinations, each mapping every field to one value.
Tags = Sequence[Mapping[str, str]]
# One combination as a tuple of values in definition field order.
Combination = tuple[str, ...]


class InvalidTags(ValueError):
    """Raised when proposed tags are not a valid list of combinations; names every problem."""

    def __init__(self, problems: list[str]) -> None:
        """Keep the problems for callers that show them one by one.

        Args:
            problems: Every problem found.
        """
        super().__init__("; ".join(problems))
        self.problems = problems


class Grant(BaseModel):
    """One permission: AND across attributes, OR within an attribute, for the listed actions."""

    model_config = ConfigDict(extra="forbid")

    conditions: dict[str, list[str]]
    actions: list[Action]
    provenance: str = ""

    @field_validator("conditions")
    @classmethod
    def strip_values(cls, conditions: dict[str, list[str]]) -> dict[str, list[str]]:
        """Trim, de-duplicate and sort the values of every condition.

        Args:
            conditions: Allowed values per attribute.

        Returns:
            The same conditions with clean, sorted values.
        """
        return {
            name: sorted({value.strip() for value in values}) for name, values in conditions.items()
        }


@dataclass(frozen=True)
class Attributes:
    """The document attributes, which are required, and their allowed values."""

    names: tuple[str, ...]
    required: tuple[str, ...]
    allowed: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class Definition:
    """The authorization object as the definition role describes it."""

    attributes: Attributes
    actions: tuple[Action, ...]


class Role(BaseModel):
    """One authorization role: what it grants, and who holds it today."""

    name: str
    description: str = ""
    grants: list[Grant]
    holders: list[str]


@dataclass(frozen=True)
class RoleMatch:
    """A role that lets its holders read a document, the permissions that do it, and which of
    the document's combinations they cover."""

    role: Role
    via: list[str]
    covers: list[dict[str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class Decision:
    """Whether an action is allowed, and the reason when it is not."""

    allowed: bool
    reason: str = ""


@dataclass(frozen=True)
class Explanation:
    """Every grant a person holds, and whether it lets them take the action on these tags."""

    user: str
    action: Action
    tags: list[dict[str, str]]
    allowed: bool
    reason: str = ""
    via: list[str] = field(default_factory=list)
    refused: list[tuple[str, str]] = field(default_factory=list)
    # Each permission in `via`, with the document combinations it covers.
    covers: dict[str, list[dict[str, str]]] = field(default_factory=dict)


def split_values(raw: Iterable[str]) -> list[str]:
    """Read a Keycloak attribute as a list of values.

    Keycloak stores each attribute as a list of strings, and the realm writes several values
    as one comma-separated string, sometimes with spaces after the commas.

    Args:
        raw: The attribute's strings as Keycloak returns them.

    Returns:
        Every non-blank value, trimmed, in order of first appearance.
    """
    values: list[str] = []
    for text in raw:
        for part in text.split(","):
            if (value := part.strip()) and value not in values:
                values.append(value)
    return values


def definition_from_role(role: KeycloakRole) -> Definition:
    """Read the attributes and activities of the authorization object from its definition role.

    Args:
        role: The definition role, with its attributes.

    Returns:
        The attribute names, required names, allowed values and allowed actions.

    Raises:
        EntitlementLookupFailed: The definition is incomplete or names an unknown activity.
    """
    attributes = role.attributes
    names = tuple(split_values(attributes.get("fields", [])))
    required = tuple(split_values(attributes.get("required", [])))
    if not names:
        raise EntitlementLookupFailed(f"{role.name} lists no fields")
    if stray := sorted(set(required) - set(names)):
        raise EntitlementLookupFailed(f"{role.name} requires unlisted fields {', '.join(stray)}")
    # Documents are tagged with complete combinations, so a field that may be left out would
    # make some combinations incomplete.
    if optional := [name for name in names if name not in required]:
        raise EntitlementLookupFailed(
            f"{role.name} must require every field; {', '.join(optional)} is not required"
        )
    reserved = [name for name in names if name in ("object", "activity", "fields", "required")]
    if reserved:
        raise EntitlementLookupFailed(f"{role.name} uses reserved field names {reserved}")
    allowed = {name: tuple(split_values(attributes.get(name, []))) for name in names}
    if blank := [name for name, values in allowed.items() if not values or ANY in values]:
        raise EntitlementLookupFailed(f"{role.name} gives no value list for {', '.join(blank)}")
    activities = split_values(attributes.get("activity", []))
    if not activities:
        raise EntitlementLookupFailed(f"{role.name} lists no activities")
    if unknown := [value for value in activities if value not in ACTIONS]:
        raise EntitlementLookupFailed(f"{role.name} names unknown activities {unknown}")
    return Definition(Attributes(names, required, allowed), tuple(activities))  # type: ignore[arg-type]


def grant_from_role(role: KeycloakRole, definition: Definition) -> Grant | None:
    """Turn one authorization role into one grant, failing on anything it cannot map exactly.

    Args:
        role: A client role with its attributes.
        definition: The authorization object's definition.

    Returns:
        The role's grant, or None for a role that carries no attributes (a composite) or is the
        definition role itself.

    Raises:
        EntitlementLookupFailed: The role's attributes do not fit the definition.
    """
    if role.name == DEFINITION_ROLE or not role.attributes:
        return None
    raw = dict(role.attributes)
    objects = split_values(raw.pop("object", []))
    if objects != [OBJECT]:
        raise EntitlementLookupFailed(f"{role.name} is not for object {OBJECT!r}: {objects}")
    actions = _actions(role.name, split_values(raw.pop("activity", [])), definition)

    attributes = definition.attributes
    if unknown := sorted(set(raw) - set(attributes.names)):
        raise EntitlementLookupFailed(f"{role.name} has unknown attributes {', '.join(unknown)}")
    if missing := [name for name in attributes.required if name not in raw]:
        raise EntitlementLookupFailed(f"{role.name} does not state {', '.join(missing)}")
    conditions = {}
    for name, strings in raw.items():
        values = split_values(strings)
        if not values:
            raise EntitlementLookupFailed(f"{role.name} has a blank {name}")
        if ANY in values:
            if len(values) > 1:
                raise EntitlementLookupFailed(f"{role.name} mixes {ANY!r} with values in {name}")
        elif invalid := [value for value in values if value not in attributes.allowed[name]]:
            raise EntitlementLookupFailed(f"{role.name} has {name} values not defined: {invalid}")
        conditions[name] = values
    return Grant(conditions=conditions, actions=actions, provenance=role.name)


def _actions(role: str, values: list[str], definition: Definition) -> list[Action]:
    if values == [ANY]:
        return list(definition.actions)
    if not values or ANY in values:
        raise EntitlementLookupFailed(f"{role} has no usable activity: {values}")
    if unknown := [value for value in values if value not in definition.actions]:
        raise EntitlementLookupFailed(f"{role} names activities not defined: {unknown}")
    return values  # type: ignore[return-value]


def grants_from_roles(roles: Iterable[KeycloakRole], definition: Definition) -> list[Grant]:
    """Turn a person's effective roles into grants: one per authorization role, never merged.

    Args:
        roles: The person's effective client roles, with attributes.
        definition: The authorization object's definition.

    Returns:
        One grant per authorization role, sorted by role name.

    Raises:
        EntitlementLookupFailed: Any role cannot be mapped exactly; no partial result is given.
    """
    grants = [grant_from_role(role, definition) for role in roles]
    return sorted((g for g in grants if g is not None), key=lambda g: g.provenance)


def grant_problem(grant: Grant, attributes: Attributes) -> str | None:
    """Say why a grant cannot be used. Unusable grants are dropped, never widened.

    Args:
        grant: The grant to check.
        attributes: The document attributes.

    Returns:
        A reason, or None when the grant is usable.
    """
    if not grant.conditions:
        return "it states no attributes"
    if unknown := sorted(set(grant.conditions) - set(attributes.names)):
        return f"unknown attributes {', '.join(unknown)}"
    if missing := [name for name in attributes.names if name not in grant.conditions]:
        return f"it does not state {', '.join(missing)}"
    for name, values in grant.conditions.items():
        if not values or "" in values:
            return f"{name} has a blank or missing value"
        if ANY in values and len(values) > 1:
            return f"{name} mixes {ANY!r} with values"
    return None


def check_tags(raw: Any, attributes: Attributes) -> list[dict[str, str]]:
    """Validate proposed tags and return them in canonical form.

    Args:
        raw: The tags as sent: a list of objects, each mapping every field to one value.
        attributes: The document attributes.

    Returns:
        The combinations, each with its fields in definition order, sorted and without repeats.

    Raises:
        InvalidTags: The tags are not a non-empty list of complete, defined, distinct
            combinations; every problem is named.
    """
    shape = ", ".join(f'"{name}": "…"' for name in attributes.names)
    if not isinstance(raw, list):
        raise InvalidTags([f"tags must be a list of combinations such as [{{{shape}}}]"])
    if not raw:
        raise InvalidTags(["tags must list at least one combination"])
    problems: list[str] = []
    seen: list[Combination] = []
    for position, item in enumerate(raw, start=1):
        if not isinstance(item, Mapping):
            problems.append(f"combination {position} is not an object such as {{{shape}}}")
            continue
        found = _combination_problems(position, item, attributes)
        if found:
            problems.extend(found)
            continue
        combination = tuple(str(item[name]).strip() for name in attributes.names)
        if combination in seen:
            problems.append(f"{describe(combination, attributes)} is listed more than once")
        else:
            seen.append(combination)
    if problems:
        raise InvalidTags(problems)
    return to_dicts(seen, attributes)


def _combination_problems(position: int, item: Mapping, attributes: Attributes) -> list[str]:
    problems = []
    if missing := [name for name in attributes.names if name not in item]:
        problems.append(f"combination {position} has no {', '.join(missing)}")
    if extra := sorted(str(name) for name in set(item) - set(attributes.names)):
        problems.append(f"combination {position} has unknown fields {', '.join(extra)}")
    for name in attributes.names:
        if name not in item:
            continue
        value = item[name]
        if not isinstance(value, str) or not value.strip():
            problems.append(f"combination {position} needs one {name} value")
        elif value.strip() == ANY:
            problems.append(f"{ANY!r} is not a document tag value")
        elif value.strip() not in attributes.allowed.get(name, ()):
            problems.append(f"{name} {value.strip()!r} is not in the defined list")
    return problems


def combinations_of(tags: Tags, attributes: Attributes) -> set[Combination]:
    """Read a document's combinations as tuples; an incomplete one is left out, never guessed.

    Args:
        tags: The document's tags.
        attributes: The document attributes.

    Returns:
        Each complete combination, values in definition field order.
    """
    held: set[Combination] = set()
    # Tags in any other shape, such as the old attribute-to-values object, carry nothing.
    if not isinstance(tags, Sequence) or isinstance(tags, str):
        return held
    for item in tags:
        if not isinstance(item, Mapping):
            continue
        values = tuple(str(item.get(name, "")).strip() for name in attributes.names)
        if all(values) and len(item) == len(attributes.names):
            held.add(values)
    return held


def to_dicts(combinations: Iterable[Combination], attributes: Attributes) -> list[dict[str, str]]:
    """Turn combination tuples into sorted objects with fields in definition order.

    Args:
        combinations: The combinations as tuples.
        attributes: The document attributes.

    Returns:
        One object per combination.
    """
    return [dict(zip(attributes.names, values, strict=True)) for values in sorted(combinations)]


def describe(combination: Combination, attributes: Attributes) -> str:
    """Name a combination for a person, such as "(area hr, level 3)".

    Args:
        combination: The values in definition field order.
        attributes: The document attributes.

    Returns:
        The combination in words.
    """
    pairs = zip(attributes.names, combination, strict=True)
    return "(" + ", ".join(f"{name} {value}" for name, value in pairs) + ")"


def _described(combinations: Iterable[Combination], attributes: Attributes) -> str:
    return ", ".join(describe(c, attributes) for c in sorted(combinations))


def all_combinations(attributes: Attributes) -> set[Combination]:
    """Every combination the definition allows.

    Args:
        attributes: The document attributes.

    Returns:
        The cartesian product of each field's defined values.
    """
    return set(product(*(attributes.allowed.get(name, ()) for name in attributes.names)))


def grant_combinations(grant: Grant, attributes: Attributes) -> set[Combination]:
    """Every combination one grant covers; `*` stands for each defined value of its field.

    Args:
        grant: The grant.
        attributes: The document attributes.

    Returns:
        The combinations, or none for an unusable grant.
    """
    if grant_problem(grant, attributes):
        return set()
    choices = []
    for name in attributes.names:
        values = grant.conditions[name]
        choices.append(attributes.allowed.get(name, ()) if values == [ANY] else values)
    return set(product(*choices))


def why_not(grant: Grant, tags: Tags, attributes: Attributes) -> str | None:
    """Say why a grant does not let its holder read a document.

    This is the reference meaning of display: the store filter must admit exactly the documents
    for which some grant gives None.

    Args:
        grant: One of the reader's grants.
        tags: The document's tags.
        attributes: The document attributes.

    Returns:
        A reason, or None when the grant covers at least one of the document's combinations.
    """
    if "display" not in grant.actions:
        return "it does not allow display"
    if problem := grant_problem(grant, attributes):
        return f"it is unusable: {problem}"
    held = combinations_of(tags, attributes)
    if not held:
        return "the document lists no combinations"
    if grant_combinations(grant, attributes) & held:
        return None
    granted = ", ".join(f"{name} {' | '.join(grant.conditions[name])}" for name in attributes.names)
    return (
        f"it covers none of the document's combinations {_described(held, attributes)}; "
        f"it grants {granted}"
    )


def reaches(grant: Grant, tags: Tags, attributes: Attributes) -> bool:
    """Whether a grant lets its holder read a document; the store filter must agree.

    Args:
        grant: One of the reader's grants.
        tags: The document's tags.
        attributes: The document attributes.

    Returns:
        True when `why_not` finds no reason.
    """
    return why_not(grant, tags, attributes) is None


def roles_granting(tags: Tags, roles: Iterable[Role], attributes: Attributes) -> list[RoleMatch]:
    """Find the roles whose holders may read a document, and the combinations each covers.

    Args:
        tags: The document's tags.
        roles: Every authorization role.
        attributes: The document attributes.

    Returns:
        Each role with at least one permission that reaches the document, those permissions,
        and the document combinations they cover.
    """
    held = combinations_of(tags, attributes)
    matches = []
    for role in roles:
        reaching = [grant for grant in role.grants if reaches(grant, tags, attributes)]
        if reaching:
            covered = set().union(*(grant_combinations(g, attributes) for g in reaching)) & held
            matches.append(
                RoleMatch(role, [g.provenance for g in reaching], to_dicts(covered, attributes))
            )
    return matches


def why_not_write(grant: Grant, action: Action, tags: Tags, attributes: Attributes) -> str | None:
    """Say why one grant does not cover a write. It must cover every combination.

    Args:
        grant: One of the person's grants.
        action: The write action: create, change or delete.
        tags: The document's tags.
        attributes: The document attributes.

    Returns:
        A reason, or None when this grant alone covers the write.
    """
    if action not in grant.actions:
        return f"it does not allow {action}"
    if problem := grant_problem(grant, attributes):
        return f"it is unusable: {problem}"
    held = combinations_of(tags, attributes)
    if not held:
        # Tags that no longer fit the definition can be cleaned up only by a grant over every
        # combination, the same rule as a reset.
        if covers_all(grant, action, attributes):
            return None
        return "the document lists no usable combinations"
    if missing := sorted(held - grant_combinations(grant, attributes)):
        return f"it does not cover {describe(missing[0], attributes)}"
    return None


def covers(grant: Grant, action: Action, tags: Tags, attributes: Attributes) -> bool:
    """Whether one grant alone covers a write; combinations are never split across grants.

    Args:
        grant: One of the person's grants.
        action: The write action.
        tags: The document's tags.
        attributes: The document attributes.

    Returns:
        True when `why_not_write` finds no reason.
    """
    return why_not_write(grant, action, tags, attributes) is None


def covers_all(grant: Grant, action: Action, attributes: Attributes) -> bool:
    """Whether one grant allows an action on every possible document, whatever its tags.

    The answer depends only on the grant and the definition, so stored documents whose tags
    no longer fit the definition cannot block it.

    Args:
        grant: One of the person's grants.
        action: The action, such as delete.
        attributes: The document attributes.

    Returns:
        True when the grant allows the action and covers every defined combination.
    """
    every = all_combinations(attributes)
    return (
        action in grant.actions and bool(every) and grant_combinations(grant, attributes) == every
    )


def authorise(grants: list[Grant], action: Action, tags: Tags, attributes: Attributes) -> Decision:
    """Decide a write. A single grant must cover every combination of the document.

    Args:
        grants: The person's grants.
        action: The write action.
        tags: The document's tags.
        attributes: The document attributes.

    Returns:
        Allowed, or refused with the most specific reason available.
    """
    if any(covers(grant, action, tags, attributes) for grant in grants):
        return Decision(True)

    permitting = [g for g in grants if action in g.actions and not grant_problem(g, attributes)]
    if not permitting:
        return Decision(False, f"no permission allows {action}")
    held = combinations_of(tags, attributes)
    if not held:
        return Decision(
            False,
            f"the document lists no usable combinations; only a permission over every "
            f"combination may {action} it",
        )
    for combination in sorted(held):
        if not any(combination in grant_combinations(g, attributes) for g in permitting):
            named = describe(combination, attributes)
            return Decision(False, f"not permitted to {action} documents for {named}")
    # Each combination is covered by some grant, but no single grant covers them all.
    return Decision(False, "no single permission covers every combination")


def explain(
    user: str, grants: list[Grant], action: Action, tags: Tags, attributes: Attributes
) -> Explanation:
    """Explain a decision grant by grant, using the same rules as the decision itself.

    Args:
        user: Whose grants these are, for the explanation.
        grants: The person's grants.
        action: The action to explain, display included.
        tags: The document's tags.
        attributes: The document attributes.

    Returns:
        The decision, the permissions that allow it with the combinations each covers, and
        each refused permission's reason.
    """
    held = combinations_of(tags, attributes)
    via, refused, covered = [], [], {}
    for grant in grants:
        reason = (
            why_not(grant, tags, attributes)
            if action == "display"
            else why_not_write(grant, action, tags, attributes)
        )
        name = grant.provenance or "unnamed permission"
        if reason is None:
            via.append(name)
            covered[name] = to_dicts(grant_combinations(grant, attributes) & held, attributes)
        else:
            refused.append((name, reason))

    if action == "display":
        allowed = bool(via)
        summary = "" if allowed else "no permission held lets this person read these tags"
    else:
        decision = authorise(grants, action, tags, attributes)
        allowed, summary = decision.allowed, decision.reason
    if not grants:
        summary = "this person holds no roles"
    return Explanation(
        user, action, to_dicts(held, attributes), allowed, summary, via, refused, covered
    )
