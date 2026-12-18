"""Build corpus/documents and corpus/manifest.json from the register and the source texts.

Run from the repository root:
    uv run --no-project --python 3.14 --with python-docx --with reportlab \\
        python corpus/tools/build_corpus.py

Each file in sources/ holds documents separated by `=== <number>`. The title, author and date
come from the document plan. Markup: `## ` heading, `- ` bullet, `| a | b |` table row. An email
starts with header lines (To, Cc, Subject, Time, Reply) and a blank line.
"""

import json
import re
import unicodedata
from datetime import UTC, datetime, timedelta, timezone
from email import policy
from email.message import EmailMessage
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from register import CORPUS, FINANCING, Planned, load
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BANK = "Mosi Corridor Development Bank"
DOMAIN = "mcdb.example"
HARARE = timezone(timedelta(hours=2))
OUT = CORPUS / "documents"


def sources() -> dict[str, str]:
    """Every source text by document number."""
    found = {}
    for path in sorted((Path(__file__).parent / "sources").glob("*.txt")):
        parts = re.split(r"^=== (\d\d)\n", path.read_text(encoding="utf-8"), flags=re.M)
        for number, body in zip(parts[1::2], parts[2::2], strict=True):
            if number in found:
                raise SystemExit(f"document {number} is written twice")
            found[number] = body.strip()
    return found


def blocks(body: str) -> list[tuple[str, object]]:
    """Split a source text into headings, paragraphs, bullets and tables."""
    result = []
    for chunk in re.split(r"\n\s*\n", body):
        lines = chunk.strip().splitlines()
        if lines[0].startswith("## "):
            result.append(("heading", lines[0][3:]))
            lines = lines[1:]
        if not lines:
            continue
        if lines[0].startswith("|"):
            result.append(("table", [[c.strip() for c in x[1:-1].split("|")] for x in lines]))
        elif lines[0].startswith("- "):
            result += [("bullet", line[2:]) for line in lines]
        else:
            result.append(("paragraph", " ".join(lines)))
    return result


def long_date(iso: str) -> str:
    """An ISO date as, for example, 2 December 2026."""
    day = datetime.fromisoformat(iso)
    return f"{day.day} {day:%B %Y}"


def byline(doc: Planned, staff: dict[str, str]) -> str:
    return f"{doc.author}, {staff[doc.author]}"


def write_docx(doc: Planned, body: str, staff: dict[str, str]) -> None:
    word = Document()
    stamp = datetime.fromisoformat(doc.date).replace(hour=9)
    core = word.core_properties
    core.author = core.last_modified_by = doc.author
    core.title, core.comments, core.keywords = doc.title, "", ""
    core.created = core.modified = stamp
    word.sections[0].header.paragraphs[0].text = BANK
    word.add_heading(doc.title, 0)
    word.add_paragraph(f"{byline(doc, staff)}\n{long_date(doc.date)}")
    for kind, content in blocks(body):
        if kind == "heading":
            word.add_heading(content, 1)
        elif kind == "bullet":
            word.add_paragraph(content, style="List Bullet")
        elif kind == "paragraph":
            word.add_paragraph(content)
        else:
            table = word.add_table(rows=0, cols=len(content[0]), style="Light Grid Accent 1")
            for row in content:
                for cell, value in zip(table.add_row().cells, row, strict=True):
                    cell.text = value
            word.add_paragraph()
    word.save(str(OUT / doc.file))


def write_pdf(doc: Planned, body: str, staff: dict[str, str]) -> None:
    text = ParagraphStyle("text", fontName="Helvetica", fontSize=10.5, leading=15, spaceAfter=8)
    head = ParagraphStyle("head", text, fontName="Helvetica-Bold", fontSize=12.5, spaceBefore=8)
    title = ParagraphStyle("title", head, fontSize=17, leading=21)
    small = ParagraphStyle("small", text, textColor=colors.HexColor("#555555"))
    cell = ParagraphStyle("cell", text, fontSize=9.5, leading=12, spaceAfter=0)
    flow = [
        Paragraph(BANK, small),
        Paragraph(escape(doc.title), title),
        Paragraph(f"{escape(byline(doc, staff))}<br/>{long_date(doc.date)}", small),
    ]
    for kind, content in blocks(body):
        if kind == "table":
            rows = [[Paragraph(escape(value), cell) for value in row] for row in content]
            table = Table(rows, hAlign="LEFT", colWidths=[455 / len(rows[0])] * len(rows[0]))
            table.setStyle(
                TableStyle(
                    [
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#bbbbbb")),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf2")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            flow += [table, Spacer(1, 10)]
        else:
            mark = "• " if kind == "bullet" else ""
            flow.append(Paragraph(mark + escape(content), head if kind == "heading" else text))
    SimpleDocTemplate(
        str(OUT / doc.file), title=doc.title, author=doc.author, subject="", creator=BANK,
        producer=BANK, leftMargin=70, rightMargin=70, topMargin=60, bottomMargin=60, invariant=1,
    ).build(flow)


def address(name: str) -> str:
    """A staff member's address; an outside contact is already written as `Name <address>`."""
    if "<" in name:
        return name
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return f"{name} <{ascii_name.lower().replace(' ', '.')}@{DOMAIN}>"


def write_eml(doc: Planned, body: str, staff: dict[str, str]) -> None:
    head, text = body.split("\n\n", 1)
    fields = dict(line.split(": ", 1) for line in head.splitlines())
    message = EmailMessage(policy=policy.default.clone(max_line_length=200))
    message["From"] = address(doc.author)
    message["To"] = ", ".join(address(n) for n in fields["To"].split("; "))
    if "Cc" in fields:
        message["Cc"] = ", ".join(address(n) for n in fields["Cc"].split("; "))
    message["Subject"] = fields.get("Subject", doc.title)
    sent = datetime.fromisoformat(f"{doc.date}T{fields['Time']}").replace(tzinfo=HARARE)
    message["Date"] = sent
    stamp = sent.astimezone(UTC)
    message["Message-ID"] = f"<{stamp:%Y%m%d%H%M%S}.{doc.no}@{DOMAIN}>"
    if fields.get("Reply"):
        earlier = datetime.fromisoformat(fields["Reply"]).replace(tzinfo=HARARE).astimezone(UTC)
        parent = f"<{earlier:%Y%m%d%H%M%S}.{doc.no}@{DOMAIN}>"
        message["In-Reply-To"] = message["References"] = parent
    message.set_content(text + "\n", cte="8bit")
    (OUT / doc.file).write_bytes(message.as_bytes())


def write_txt(doc: Planned, body: str, staff: dict[str, str]) -> None:
    body = re.sub(r"^## (.+)$", lambda m: m[1].upper(), body, flags=re.M)
    head = f"{doc.title}\n{byline(doc, staff)}\n{long_date(doc.date)}"
    (OUT / doc.file).write_text(f"{head}\n\n{body}\n", encoding="utf-8")


def main() -> None:
    """Write all files and the manifest."""
    _, plan, staff = load()
    texts = sources()
    OUT.mkdir(parents=True, exist_ok=True)
    writers = {"docx": write_docx, "pdf": write_pdf, "eml": write_eml, "txt": write_txt}
    entries = []
    for doc in plan:
        writers[doc.format](doc, texts[doc.no], staff)
        entries.append(
            {
                "file": f"documents/{doc.file}", "title": doc.title, "type": doc.type,
                "format": doc.format, "author": doc.author, "date": doc.date,
                "project": doc.project, "financing": FINANCING[doc.project],
                "area": doc.areas, "level": doc.level, "fact_ids": sorted(doc.fact_ids),
                "tags": [{"area": area, "level": str(doc.level)} for area in doc.areas],
            }
        )
    (CORPUS / "manifest.json").write_text(
        json.dumps({"documents": entries}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(entries)} documents written")


if __name__ == "__main__":
    main()
