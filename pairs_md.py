"""Read and write the day files in pairs/ (day01.md, day02.md, ...).

Each block in a day file looks like:

    ## Q001 · genre · topic

    Question: ...

    ### Claude

    <draft>

    ### Kavi

    <my edit, or SKIP>

    ---
"""
import re
from datetime import date
from pathlib import Path

PAIRS_DIR = Path("pairs")

HEADER = """# myvoice pairs — {day} ({today})

Status: editing

How to use this file:

- When you have gone through every block, change the status above to `done`.
  Only days marked done are used for training.
- Edit only the text under `### Kavi`. {start}
- Change only what does not sound like you. Leave good sentences alone.
- Keep the facts. If a fact in the draft is wrong, fix it in both sections.
- Keep lists, code lines and maths as they are, unless you would really write them differently.
- Type `SKIP` as the only text under `### Kavi` to drop a block.
- A block left unchanged counts as 'already sounds like me'.

---
"""

START_FROM_CLAUDE = "It starts as a copy of Claude's draft."
START_FROM_MODEL = "It starts as the current model's rewrite of the draft, so there should be less to change."


def day_files():
    return sorted(PAIRS_DIR.glob("day*.md"))


def parse_day(path):
    """All blocks of one day file, including skipped ones (kavi == "")."""
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^## (Q\d+.*)$", text, flags=re.M)
    # parts: [header, title1, body1, title2, body2, ...]
    for title, body in zip(parts[1::2], parts[2::2]):
        qid, *rest = [part.strip() for part in title.split("·")]
        question = re.search(r"^Question:\s*(.*)$", body, flags=re.M)
        claude = re.search(r"^### Claude\n(.*?)^### Kavi", body, flags=re.M | re.S)
        kavi = re.search(r"^### Kavi\n(.*)", body, flags=re.M | re.S)
        if not claude or not kavi:
            print(f"  {path.name} {qid}: could not find both sections, skipped")
            continue

        claude = claude.group(1).strip()
        kavi = re.sub(r"\n-{3,}\s*$", "", kavi.group(1).strip()).strip()
        if kavi.upper() == "SKIP":
            kavi = ""

        yield {
            "id": f"{path.stem}-{qid}",
            "genre": rest[0] if rest else "",
            "topic": rest[1] if len(rest) > 1 else "",
            "question": question.group(1).strip() if question else "",
            "claude": claude,
            "kavi": kavi,
            "unchanged": claude == kavi,
        }


def is_done(path):
    """A day counts once its status line says done. Files without a status line (day01) count as done."""
    status = re.search(r"^Status:\s*(\w+)", path.read_text(encoding="utf-8"), flags=re.M)
    return status is None or status.group(1).lower() == "done"


def all_pairs():
    """Every block from the finished day files, skipped blocks left out."""
    return [p for path in day_files() if is_done(path) for p in parse_day(path) if p["kavi"]]


def next_day_path():
    numbers = [int(m.group(1)) for p in day_files() if (m := re.match(r"day(\d+)", p.stem))]
    return PAIRS_DIR / f"day{max(numbers, default=0) + 1:02d}.md"


def write_day(path, blocks, from_model=False):
    """blocks: dicts with genre, topic, question, claude and start (the text under ### Kavi)."""
    today = date.today().strftime("%d %b %Y")
    out = [HEADER.format(day=path.stem, today=today, start=START_FROM_MODEL if from_model else START_FROM_CLAUDE)]
    for i, b in enumerate(blocks, start=1):
        out.append(
            f"\n## Q{i:03d} · {b['genre']} · {b['topic']}\n\n"
            f"Question: {b['question']}\n\n"
            f"### Claude\n\n{b['claude'].strip()}\n\n"
            f"### Kavi\n\n{b['start'].strip()}\n\n---\n"
        )
    path.parent.mkdir(exist_ok=True)
    path.write_text("".join(out), encoding="utf-8")
