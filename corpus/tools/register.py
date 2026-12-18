"""Read the fact register, staff and document plan from corpus/project-reference.md."""

import re
from dataclasses import dataclass
from pathlib import Path

CORPUS = Path(__file__).resolve().parent.parent
REFERENCE = CORPUS / "project-reference.md"
AREAS = ("operations", "finance", "it", "hr", "insurance", "audit", "legal")
FINANCING = {
    "P1": "sovereign", "P2": "sovereign", "P3": "non-sovereign", "P4": "non-sovereign",
    "none": "none",
}


@dataclass(frozen=True)
class Fact:
    """One register row; `only_in` is the single permitted document of a unique fact."""

    id: str
    text: str
    allowed: dict[str, int]
    strings: tuple[str, ...]
    only_in: str

    def permitted(self, areas: list[str], level: int) -> bool:
        """Whether every area allows the fact at this level."""
        return all(self.allowed.get(area, 99) <= level for area in areas)

    def found_in(self, text: str) -> bool:
        """Whether any search string occurs in the text as whole words and numbers."""
        return any(
            re.search(r"(?<![\w.])" + re.escape(s) + r"(?!\w)", text) for s in self.strings
        )


@dataclass(frozen=True)
class Planned:
    """One row of the document plan."""

    no: str
    file: str
    title: str
    type: str
    format: str
    author: str
    date: str
    project: str
    areas: list[str]
    level: int
    fact_ids: list[str]


def normalise(text: str) -> str:
    """Lower-case the text, with straight apostrophes and single spaces."""
    return re.sub(r"\s+", " ", text.replace("’", "'")).lower()


def _rows(text: str) -> list[list[str]]:
    lines = [line for line in text.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line[1:-1].split("|")] for line in lines]


def load() -> tuple[dict[str, Fact], list[Planned], dict[str, str]]:
    """Return the facts by id, the planned documents, and each staff member's job title."""
    text = REFERENCE.read_text(encoding="utf-8")
    facts, plan, staff = {}, [], {}
    for row in _rows(text):
        if len(row) == 5 and re.fullmatch(r"[A-Z0-9]{2,3}-\d\d", row[0]):
            allowed = (
                dict.fromkeys(AREAS, 1)
                if row[2] == "all 1"
                else {p.split()[0]: int(p.split()[1]) for p in row[2].split(", ")}
            )
            strings = tuple(normalise(s.strip()) for s in row[3].split(";"))
            facts[row[0]] = Fact(row[0], row[1], allowed, strings, row[4])
        elif len(row) == 11 and row[0].isdigit():
            plan.append(Planned(*row[:8], row[8].split(", "), int(row[9]), row[10].split(", ")))
    section = text.split("## 2.")[1].split("## 3.")[0]
    for row in _rows(section)[2:]:
        for person in row[2].split("; "):
            name, title = person.split(", ", 1)
            staff[name] = title
    return facts, plan, staff
