"""Cut the dissertation chapters into passages for the science adapter.

Reads chapters/chap01.tex ... chap09.tex (Introduction to Summary and outlook)
from the dissertation repository and writes data/thesis_passages.jsonl, one
passage of about 120-300 words per line. The LaTeX stays as it is (macros,
citations, short inline maths), so the adapter learns to write LaTeX. Passages
with display equations, or with many inline formulas, are left out.
Figures, tables, listings and algorithms are left out; section headings
only mark where one passage must end.

Usage:
    python extract_thesis.py path/to/dissertation_github
"""
import json
import re
import sys
from pathlib import Path

CHAPTERS = [f"chap{i:02d}.tex" for i in range(1, 10)]
OUT = Path("data/thesis_passages.jsonl")
MIN_WORDS = 120
MAX_WORDS = 300
MAX_INLINE_MATHS = 15   # a passage with more inline formulas than this is notation, not prose

DROP_ENVS = ["figure", "table", "minipage", "tabular", "lstlisting", "algorithm",
             "tikzpicture", "adjustbox", "floatrow", "axis", "wrapfigure"]
HEADING = re.compile(r"^\\(chapter|section|subsection|subsubsection|paragraph)\*?\{.*$", re.M)
LONE_LABEL = re.compile(r"^[ \t]*\\label\{(?!eqn)[^}]*\}[ \t]*\n?", re.M)  # section labels; equation labels stay
DISPLAY_MATHS = re.compile(r"\\begin\{(equation|align|multline|gather)\*?\}")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\\])")


def strip_comments(tex):
    """Drop % comments but keep escaped \\%."""
    lines = []
    for line in tex.splitlines():
        if re.match(r"^\s*%", line):
            continue  # a comment-only line is not a paragraph break in LaTeX
        line = re.sub(r"(?<!\\)%.*$", "", line)
        lines.append(line.rstrip())
    return "\n".join(lines)


def accept_changes(tex):
    """Resolve the changes package markup to the final text, and drop source footnotes."""
    tex = re.sub(r"\\replaced\{([^{}]*)\}\{[^{}]*\}", r"\1", tex)
    tex = re.sub(r"\\deleted\{[^{}]*\}\s?", "", tex)
    tex = re.sub(r"\\added\{([^{}]*)\}", r"\1", tex)
    return re.sub(r"\\footnotetext\{[^{}]*\}", "", tex)  # image source links


def drop_environments(tex):
    for env in DROP_ENVS:
        pattern = re.compile(rf"\\begin\{{{env}\*?\}}.*?\\end\{{{env}\*?\}}", re.S)
        tex = pattern.sub("", tex)
    return tex


# Blocks that must never be cut: display maths and lists.
MATHS = re.compile(r"\\begin\{(equation|align|multline|gather|description|itemize|enumerate)\*?\}.*?\\end\{\1\*?\}", re.S)


def join_display_maths(tex):
    """Keep an equation inside its paragraph: no blank lines in it or before it."""
    tex = MATHS.sub(lambda m: re.sub(r"\n\s*\n", "\n", m.group(0)), tex)
    return re.sub(r"\n\s*\n(\s*\\begin\{(equation|align|multline|gather))", r"\n\1", tex)


def sections(tex):
    """Text between headings, as lists of paragraphs."""
    for block in HEADING.split(tex)[::2]:  # split() also returns the captured heading type
        block = LONE_LABEL.sub("", block)
        paragraphs = [re.sub(r"[ \t]+", " ", p).strip() for p in re.split(r"\n\s*\n", block)]
        paragraphs = [p for p in paragraphs if len(p.split()) >= 15]
        if paragraphs:
            yield paragraphs


def split_long(paragraph):
    """A paragraph over MAX_WORDS is cut at sentence ends into roughly equal parts."""
    n = len(paragraph.split())
    if n <= MAX_WORDS:
        return [paragraph]
    parts = -(-n // MAX_WORDS)
    target = n / parts
    maths = [m.group(0) for m in MATHS.finditer(paragraph)]
    for i, m in enumerate(maths):  # never cut inside a display equation
        paragraph = paragraph.replace(m, f"@@MATHS{i}@@", 1)
    sentences = SENTENCE_END.split(paragraph)
    chunks, current = [], []
    for s in sentences:
        current.append(s)
        if len(" ".join(current).split()) >= target and len(chunks) < parts - 1:
            chunks.append(" ".join(current))
            current = []
    if current:
        chunks.append(" ".join(current))
    for i, m in enumerate(maths):
        chunks = [c.replace(f"@@MATHS{i}@@", m) for c in chunks]
    return chunks


def passages(paragraphs):
    """Join short paragraphs of one section until a passage has at least MIN_WORDS."""
    current = []
    for paragraph in [c for p in paragraphs for c in split_long(p)]:
        words_now = len("\n\n".join(current).split())
        if current and (words_now >= MIN_WORDS or words_now + len(paragraph.split()) > MAX_WORDS + 60):
            yield "\n\n".join(current)
            current = []
        current.append(paragraph)
    if current:
        yield "\n\n".join(current)


def main(repo):
    rows, skipped = [], 0
    for name in CHAPTERS:
        tex = (Path(repo) / "chapters" / name).read_text(encoding="utf-8")
        tex = join_display_maths(drop_environments(accept_changes(strip_comments(tex))))
        n = 0
        for paragraphs in sections(tex):
            for text in passages(paragraphs):
                if len(text.split()) < 40 or "\\item[]" in text:
                    continue  # too short, or my publication list
                n += 1  # counted before the maths check, so ids stay the same if it changes
                if DISPLAY_MATHS.search(text) or text.count("$") > 2 * MAX_INLINE_MATHS:
                    skipped += 1
                    continue  # no equations in the pairs
                rows.append({"id": f"thesis-{name[4:6]}-{n:03d}", "text": text})
        print(f"{name}: {n} passages")

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    words = sum(len(r["text"].split()) for r in rows)
    print(f"{len(rows)} passages, {words} words, written to {OUT} ({skipped} with equations left out)")


if __name__ == "__main__":
    main(sys.argv[1])
