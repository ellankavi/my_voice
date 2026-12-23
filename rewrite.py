# Rewrite any text in my voice with the model that ./serve.sh is running.
#
# Usage:
#     pbpaste | python rewrite.py          # text from the clipboard
#     python rewrite.py draft.txt          # text from a file
#     python rewrite.py draft.txt | pbcopy # result to the clipboard
#     python rewrite.py draft.txt --claude # let Claude fix facts the rewrite got wrong
#
# With --claude, Claude only lists small fact fixes, which are applied here;
# it never rewrites the text. The model's version and the fixes go to the
# terminal (stderr), so | pbcopy still copies only the final text.
import argparse
import json
import sys
import tomllib
from pathlib import Path

from voice_client import rewrite, server_is_up

CONFIG = tomllib.load(open("config.toml", "rb"))

CHECK = """\
Below is an original text and a rewrite of it in Kavi's personal voice.
The rewrite should say the same things as the original. Check it for facts
that changed: numbers, units, names, references, technical claims, and points
that were dropped or added.

Do not rewrite the text. List only the smallest edits that fix a wrong fact.
Wording, tone and style are not errors, even where you would phrase it
differently. Each edit is an exact piece of the rewrite, copied character for
character, and what should replace it. Keep each piece short, but long enough
to occur only once in the rewrite.

Answer with a JSON array only, for example:
[{{"old": "it finds the documents", "new": "you find the documents", "why": "the model does not do the search"}}]
If nothing is wrong, answer [].

<original>
{original}
</original>

<rewrite>
{rewrite}
</rewrite>"""


def check_facts(original, rewritten):
    """Ask Claude for small fact fixes and apply them. Everything else stays as the model wrote it."""
    import anthropic

    reply = anthropic.Anthropic().messages.create(
        model=CONFIG["check"]["model"],
        max_tokens=2000,
        messages=[{"role": "user", "content": CHECK.format(original=original, rewrite=rewritten)}],
    )
    answer = "".join(block.text for block in reply.content if block.type == "text")
    try:
        edits = json.loads(answer[answer.index("["): answer.rindex("]") + 1])
    except ValueError:
        print("Could not read Claude's answer, keeping the model's rewrite.", file=sys.stderr)
        return rewritten, []

    notes = []
    for e in edits:
        count = rewritten.count(e["old"])
        if count != 1:
            notes.append(f"SKIPPED (found {count}x): {e['old']!r} -> {e['new']!r}")
            continue
        rewritten = rewritten.replace(e["old"], e["new"])
        notes.append(f"{e['old']!r} -> {e['new']!r}  ({e.get('why', '')})")
    return rewritten, notes


parser = argparse.ArgumentParser()
parser.add_argument("file", nargs="?", help="text file to rewrite (default: read from stdin)")
parser.add_argument("--temp", type=float, default=0.7)
parser.add_argument("--claude", action="store_true", help="have Claude check the rewrite for facts that changed")
args = parser.parse_args()

text = Path(args.file).read_text() if args.file else sys.stdin.read()
if not text.strip():
    sys.exit("No text given. Pipe some in (pbpaste | python rewrite.py) or pass a file.")
if not server_is_up():
    sys.exit("No model server on port 8080. Start one with ./serve.sh RUN_NAME")

result = rewrite(text, args.temp)

if args.claude:
    print(f"Model:\n{result}\n", file=sys.stderr)
    result, notes = check_facts(text, result)
    print("Claude's fixes:", *(notes or ["none"]), "", sep="\n", file=sys.stderr)

print(result)
