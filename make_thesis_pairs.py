"""Join the thesis passages with Claude's version of each into data/thesis_pairs.jsonl.

Claude's versions are in thesis_claude/chapNN.txt, each passage under a line
"=== <id>". Before saving, every pair is checked: Claude's version must keep
the same citations, cross-references, glossary entries, units and maths as my
original, so the two differ only in wording.

Usage:
    python make_thesis_pairs.py            # check and write
    python make_thesis_pairs.py --check    # only check
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path

PASSAGES = Path("data/thesis_passages.jsonl")
CLAUDE_DIR = Path("thesis_claude")
OUT = Path("data/thesis_pairs.jsonl")

# Things that must appear in both versions, the same number of times.
KEEP = re.compile(
    r"\\(?:cite\w*|cref|Cref|ref|gls\w*|SI|si|num\w*)(?:\[[^\]]*\])*(?:\{[^}]*\})+"  # commands with arguments
    r"|\$[^$]+\$"                                                                 # inline maths
    r"|\\begin\{(?:equation|align|multline|gather)\*?\}.*?\\end\{(?:equation|align|multline|gather)\*?\}",
    re.S,
)


def claude_versions():
    versions = {}
    for path in sorted(CLAUDE_DIR.glob("chap*.txt")):
        parts = re.split(r"^=== (\S+)\s*$", path.read_text(encoding="utf-8"), flags=re.M)
        for pid, text in zip(parts[1::2], parts[2::2]):
            versions[pid] = text.strip()
    return versions


def differences(mine, claude):
    a, b = Counter(KEEP.findall(mine)), Counter(KEEP.findall(claude))
    return list((a - b).elements()), list((b - a).elements())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    passages = [json.loads(line) for line in PASSAGES.open()]
    versions = claude_versions()
    pairs, problems = [], 0
    for p in passages:
        if p["id"] not in versions:
            continue
        missing, extra = differences(p["text"], versions[p["id"]])
        if missing or extra:
            problems += 1
            print(f"{p['id']}:\n  missing in Claude's version: {missing}\n  only in Claude's version: {extra}")
        ratio = len(versions[p["id"]].split()) / len(p["text"].split())
        if not 0.7 <= ratio <= 1.4:
            print(f"{p['id']}: length differs a lot ({ratio:.2f}x)")
        pairs.append({"id": p["id"], "claude": versions[p["id"]], "kavi": p["text"]})

    print(f"{len(pairs)} of {len(passages)} passages have Claude's version, {problems} with differences")
    if args.check or problems:
        return
    OUT.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pairs))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
