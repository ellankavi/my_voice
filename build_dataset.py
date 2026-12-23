"""Build the training data for one adapter: data/ADAPTER/train.jsonl and valid.jsonl.

Each adapter learns from the sources listed for it in config.toml:
    pairs   Claude's drafts that I edited by hand in pairs/day*.md. Blocks I
            edited count more (edited_weight) than blocks I left as they were.
    thesis  paragraphs of my dissertation, each with Claude's version of it
            (data/thesis_pairs.jsonl). The model learns to turn Claude's
            version back into mine.

Each pair goes to valid or train by a hash of its id, so adding new days
never moves an old pair from one set to the other.

Usage:
    python build_dataset.py general
    python build_dataset.py science --stats    # only print counts
"""
import argparse
import hashlib
import json
import tomllib
from collections import Counter
from pathlib import Path

from pairs_md import all_pairs

CONFIG = tomllib.load(open("config.toml", "rb"))
DATA = Path("data")


def is_valid(pair_id):
    """Same answer for the same id on every run."""
    h = int(hashlib.md5(pair_id.encode()).hexdigest(), 16)
    return (h % 1000) / 1000 < CONFIG["data"]["valid_share"]


def row(pair_id, source, claude_text, my_text, weight):
    return {
        "id": pair_id,
        "source": source,
        "weight": weight,
        "messages": [
            {"role": "system", "content": CONFIG["instruction"]},
            {"role": "user", "content": claude_text},
            {"role": "assistant", "content": my_text},
        ],
    }


def pairs_rows():
    w = CONFIG["data"]
    for p in all_pairs():
        if p["unchanged"]:
            yield row(p["id"], "unchanged", p["claude"], p["kavi"], w["unchanged_weight"])
        else:
            yield row(p["id"], "edited", p["claude"], p["kavi"], w["edited_weight"])


def thesis_rows():
    path = DATA / "thesis_pairs.jsonl"
    if not path.exists():
        raise SystemExit(f"{path} is missing: the thesis pairs have not been made yet.")
    for line in path.open():
        p = json.loads(line)
        yield row(p["id"], "thesis", p["claude"], p["kavi"], 1)


SOURCES = {"pairs": pairs_rows, "thesis": thesis_rows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("adapter", choices=list(CONFIG["adapters"]))
    parser.add_argument("--stats", action="store_true")
    args = parser.parse_args()

    rows = [r for source in CONFIG["adapters"][args.adapter] for r in SOURCES[source]()]
    train = [r for r in rows if not is_valid(r["id"])]
    valid = [r for r in rows if is_valid(r["id"])]

    for name, part in (("train", train), ("valid", valid)):
        counts = Counter(r["source"] for r in part)
        print(f"{name:5}: {len(part):4} pairs  " + "  ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"training examples after weighting: {sum(r['weight'] for r in train)}")

    if args.stats:
        return
    out = DATA / args.adapter
    out.mkdir(parents=True, exist_ok=True)
    for name, part in (("train", train), ("valid", valid)):
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part))
    print(f"wrote {out}/train.jsonl and {out}/valid.jsonl")


if __name__ == "__main__":
    main()
