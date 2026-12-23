"""Check a trained model on pairs it never saw: Claude's text, the model's rewrite, my real text.

Writes runs/NAME/compare.md to read side by side. Needs ./serve.sh NAME running.

Usage:
    python compare.py science1
    python compare.py science1 -n 5     # only the first 5 held-back pairs
"""
import argparse
import json
from pathlib import Path

from voice_client import rewrite, server_is_up

parser = argparse.ArgumentParser()
parser.add_argument("name", help="run name, e.g. science1")
parser.add_argument("-n", type=int, default=None, help="compare only this many pairs")
args = parser.parse_args()

if not server_is_up():
    raise SystemExit(f"No model server on port 8080. Start it with ./serve.sh {args.name}")

run = Path("runs") / args.name
adapter = json.loads((run / "info.json").read_text())["adapter"]
rows = [json.loads(line) for line in Path(f"data/{adapter}/valid.jsonl").open()][: args.n]

out = [f"# {args.name} ({adapter}): model vs. me on {len(rows)} held-back pairs\n"]
for i, r in enumerate(rows, start=1):
    _, claude, mine = (m["content"] for m in r["messages"])
    print(f"{i}/{len(rows)} {r['id']}")
    out.append(
        f"\n## {r['id']} ({r['source']})\n\n"
        f"### Claude\n\n{claude}\n\n"
        f"### Model\n\n{rewrite(claude)}\n\n"
        f"### Me\n\n{mine}\n\n---\n"
    )

(run / "compare.md").write_text("".join(out))
print(f"wrote {run}/compare.md")
