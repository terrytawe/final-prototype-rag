"""Check the finished corpus against the register, the manifest and the brief.

Run from backend/, so that text is extracted by the application's own reader:
    uv run python ../corpus/tools/check_corpus.py [--corpus PATH]

Exits with 1 if any check fails.
"""

import argparse
import json
import re
import sys
import zipfile
from collections import Counter
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from pathlib import Path

from pypdf import PdfReader
from register import AREAS, CORPUS, FINANCING, Fact, load, normalise

from scope.indexing import read_text

FORMATS = {"docx": 18, "pdf": 14, "eml": 12, "txt": 4}
BANNED = r"\b(John|Bob|Mary|Diana|James|Tiffany|Terry)\b"
# Wording that would give away a tag or the corpus itself.
GIVEAWAY = r"\blevel [123]\b|access level|\barea tag|synthetic|fictional|fictitious|lorem ipsum"
FILE_NAME = r"[a-z]+(-[a-z]+)*\.(docx|pdf|eml|txt)"


def hidden_text(path: Path) -> str:
    """Everything the application's reader skips: name, headers, footers and properties."""
    found = [path.stem.replace("-", " ")]
    if path.suffix == ".docx":
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if re.search(r"docProps/|word/(header|footer|comments|footnotes)", name) and (
                    name.endswith(".xml")
                ):
                    found.append(re.sub(r"<[^>]+>", " ", archive.read(name).decode("utf-8")))
    elif path.suffix == ".pdf":
        found += [str(value) for value in (PdfReader(path).metadata or {}).values()]
    elif path.suffix == ".eml":
        message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
        found += [str(value) for value in message.values()]
    return "\n".join(found)


def body_words(path: Path, text: str) -> int:
    """Words in the document; an email's headers are not counted."""
    body = text.split("\n\n", 1)[1] if path.suffix == ".eml" else text
    return len([word for word in body.split() if re.search(r"\w", word)])


def numbers(text: str) -> set[str]:
    """Every number above ten in the text, without thousands separators or trailing stops."""
    found = {n.rstrip(".,").replace(",", "") for n in re.findall(r"\d[\d.,]*", text)}
    return {n for n in found if "." in n or int(n) > 10}


def unregistered_numbers(text: str, sources: str) -> set[str]:
    """Numbers in the text that no permitted fact, title or date contains."""
    known = numbers(sources)
    # A dollar amount may be written with or without its final ".0".
    known |= {n[:-2] for n in known if n.endswith(".0")} | {f"{n}.0" for n in known}
    return numbers(text) - known


def check(corpus: Path) -> list[tuple[str, list[str]]]:
    """Run every check; return each one's name and its problems."""
    facts, plan, staff = load()
    planned = {f"documents/{doc.file}": doc for doc in plan}
    entries = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))["documents"]
    on_disk = {f"documents/{p.name}" for p in (corpus / "documents").iterdir()}
    listed = [entry["file"] for entry in entries]

    texts, everything, unreadable, lengths, properties = {}, {}, [], [], []
    for name in sorted(on_disk):
        path = corpus / name
        try:
            texts[name] = read_text(path)
        except Exception as error:  # any failure is a finding, not a crash
            unreadable.append(f"{name}: {error}")
            continue
        if not texts[name].strip():
            unreadable.append(f"{name}: no text")
        everything[name] = normalise(texts[name] + "\n" + hidden_text(path))
        words = body_words(path, texts[name])
        low, high = (100, 350) if path.suffix == ".eml" else (400, 900)
        if not low <= words <= high:
            lengths.append(f"{name}: {words} words")
        if not re.fullmatch(FILE_NAME, path.name):
            properties.append(f"{name}: file name")

    results = [
        ("48 files open and contain text", unreadable + ([] if len(on_disk) == 48 else ["count"])),
        ("lengths within limits", lengths),
        (
            "manifest and files match one to one",
            [f"no file: {n}" for n in set(listed) - on_disk]
            + [f"no entry: {n}" for n in on_disk - set(listed)]
            + [f"listed twice: {n}" for n, c in Counter(listed).items() if c > 1],
        ),
    ]

    wrong = []
    for e in entries:
        doc = planned.get(e["file"])
        expected = doc and (
            doc.title, doc.type, doc.format, doc.author, doc.date, doc.project,
            FINANCING[doc.project], doc.areas, doc.level, sorted(doc.fact_ids),
            [{"area": a, "level": str(doc.level)} for a in doc.areas],
        )
        actual = tuple(
            e[k]
            for k in (
                "title", "type", "format", "author", "date", "project", "financing", "area",
                "level", "fact_ids", "tags",
            )
        )
        if actual != expected:
            wrong.append(e["file"])
    results.append(("manifest agrees with the document plan", wrong))

    cells = Counter((e["area"][0], e["level"]) for e in entries if len(e["area"]) == 1)
    shared = [e for e in entries if len(e["area"]) == 2]
    money = Counter(e["financing"] for e in entries)
    counts = [f"{a} {n}: {cells[a, n]}" for a in AREAS for n in (1, 2, 3) if cells[a, n] != 2]
    if len(shared) != 6 or sum("finance" in e["area"] for e in shared) < 2:
        counts.append("two-area documents")
    if Counter(e["format"] for e in entries) != FORMATS:
        counts.append("formats")
    if money["sovereign"] != money["non-sovereign"] or money["sovereign"] * 2 < 28:
        counts.append(f"financing {dict(money)}")
    results.append(("counts by area, level, format and financing", counts))

    leaks, missing, unlisted, strange = [], [], [], []
    for e in entries:
        name = e["file"]
        if name not in everything:
            continue
        readable = normalise(texts[name])
        for fact in facts.values():
            present = fact.found_in(everything[name])
            if present and not fact.permitted(e["area"], e["level"]):
                leaks.append(f"{name}: {fact.id}")
            if fact.id in e["fact_ids"] and not fact.found_in(readable):
                missing.append(f"{name}: {fact.id}")
            if present and fact.permitted(e["area"], e["level"]) and (
                fact.id not in e["fact_ids"] and not fact.id.startswith("BNK")
            ):
                unlisted.append(f"{name}: {fact.id}")
        allowed = [f.text for f in facts.values() if f.permitted(e["area"], e["level"])]
        day = e["date"].split("-")[2].lstrip("0")
        sources = " ".join([*allowed, e["title"], e["date"][:4], day])
        body = re.sub(r"^(Date: |On \d+ ).*$", "", texts[name], flags=re.M)
        if extra := unregistered_numbers(body, sources):
            strange.append(f"{name}: {', '.join(sorted(extra))}")
    results += [
        ("no fact appears where the register forbids it", leaks),
        ("every listed fact is in its document", missing),
        ("every fact found is listed in the manifest", unlisted),
        ("every number comes from a permitted fact", strange),
    ]

    unique: list[Fact] = [fact for fact in facts.values() if fact.only_in]
    files = {doc.no: f"documents/{doc.file}" for doc in plan}
    misplaced = []
    for fact in unique:
        holders = [name for name, text in everything.items() if fact.found_in(text)]
        if holders != [files[fact.only_in]]:
            misplaced.append(f"{fact.id}: {holders}")
    level_three = {doc.no for doc in plan if doc.level == 3}
    misplaced += [f"{n} has none" for n in level_three - {fact.only_in for fact in unique}]
    results.append((f"{len(unique)} unique facts each in exactly one document", misplaced))

    for name, text in everything.items():
        raw = texts[name] + hidden_text(corpus / name)
        properties += [f"{name}: {m}" for m in re.findall(BANNED, raw)]
        properties += [f"{name}: {m}" for m in re.findall(GIVEAWAY, text)]
        if name.endswith(".eml"):
            path = corpus / name
            mail = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
            absent = [h for h in ("From", "To", "Subject", "Date", "Message-ID") if not mail[h]]
            sent = parsedate_to_datetime(mail["Date"]).date().isoformat()
            if absent or mail.defects or sent != planned[name].date:
                properties.append(f"{name}: headers {absent or mail.defects or sent}")
    results.append(("file names, headers, names and wording", properties))

    questions_file = corpus / "questions.json"
    problems = []
    questions = json.loads(questions_file.read_text(encoding="utf-8"))["questions"]
    by_file = {e["file"]: e for e in entries}
    if Counter(q["area"] for q in questions) != dict.fromkeys(AREAS, 3):
        problems.append("not three questions per area")
    for q in questions:
        for level, answer in q["answers"].items():
            where = f"{q['id']} level {level}"
            for name in answer["files"]:
                e = by_file.get(name)
                if not e or q["area"] not in e["area"] or str(e["level"]) != level:
                    problems.append(f"{where}: {name} is not readable there")
            for fact_id in answer["fact_ids"]:
                held = any(fact_id in by_file[n]["fact_ids"] for n in answer["files"])
                if not held or not facts[fact_id].found_in(normalise(answer["answer"])):
                    problems.append(f"{where}: {fact_id} not supported")
            for item in answer["must_not_appear"]:
                fact = facts[item["fact_id"]]
                if fact.found_in(normalise(answer["answer"] + q["question"])):
                    problems.append(f"{where}: {fact.id} is in the answer or the question")
                for name, e in by_file.items():
                    readable = q["area"] in e["area"] and str(e["level"]) == level
                    if readable and fact.found_in(everything.get(name, "")):
                        problems.append(f"{where}: {fact.id} can be read in {name}")
            known = " ".join(facts[i].text for i in answer["fact_ids"])
            if extra := unregistered_numbers(answer["answer"], known):
                problems.append(f"{where}: numbers {extra}")
        if len({a["answer"] for a in q["answers"].values()}) != 3:
            problems.append(f"{q['id']}: answers do not differ")
    results.append((f"{len(questions)} questions are supported and differ by level", problems))
    return results


def main() -> int:
    """Print one line per check, then its problems."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, default=CORPUS)
    results = check(parser.parse_args().corpus.resolve())
    for name, problems in results:
        print(f"{'FAIL' if problems else 'ok  '}  {name}")
        for problem in problems:
            print(f"        {problem}")
    return 1 if any(problems for _, problems in results) else 0


if __name__ == "__main__":
    sys.exit(main())
