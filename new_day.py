"""Make the next day file, pairs/dayNN.md, with a few new blocks to edit.

Claude writes short drafts of the kinds of text I write, on my topics, and
avoids questions already used on earlier days. Under ### Kavi each block
starts as a copy of the draft or, with --from-model, as the current model's
rewrite of it (./serve.sh must be running). The second way leaves less to
edit, and the edits then show exactly where the model still gets me wrong.

Usage:
    python new_day.py                  # pairs.per_day blocks from config.toml
    python new_day.py -n 8
    python new_day.py --from-model
"""
import argparse
import json
import random
import tomllib

import anthropic

from pairs_md import all_pairs, day_files, next_day_path, parse_day, write_day

CONFIG = tomllib.load(open("config.toml", "rb"))

# How often each kind of text comes up, roughly as often as I write it.
GENRES = {
    "explanation": 3,    # answering a technical question, as in a forum or to a colleague
    "message": 3,        # email or chat to a colleague, friend or company
    "project note": 2,   # notes on my own projects
    "LinkedIn post": 1,
    "everyday": 1,       # hobbies, home, opinions
}

ABOUT_ME = """\
Kavi is a CAE engineer with a doctorate, working on occupant safety simulation
(LS-DYNA, MADYMO, human body models, ECE regulations) at an automotive supplier
near Lake Constance in Germany. He writes Python tools for his simulation
workflows, studies probability, statistics and ML (MIT MicroMasters done),
builds a personal website, plans a maths/physics YouTube channel called 1focus,
and works on side projects such as myvoice (a model that writes like him) and
an LS-DYNA keyword RAG tool. Outside work: gardening, hiking, cycling and
e-bikes, mechanical keyboards, fountain pens, macOS and Linux tools."""

ASK = """\
I am collecting training data for a model that rewrites text in Kavi's voice.
Write {n} short drafts that Kavi will then edit into his own words.

About Kavi:
{about}

Write the drafts in your own natural style; Kavi changes what doesn't sound
like him. Write each one as if Kavi were the author (first person where it
fits). Keep the facts right. Plain text only: no headings, no bold. A short
list is fine where a person would really use one. Each draft 60 to 150 words.
Vary the topics, and don't repeat or closely paraphrase these earlier questions:
{used}

The blocks, in this order:
{slots}

Answer with a JSON array only, one object per block, with the keys
"genre", "topic" (one or two words), "question" (the question or situation the
text responds to, one sentence) and "draft"."""


def draft_blocks(n, used_questions, seed):
    rng = random.Random(seed)
    genres = rng.choices(list(GENRES), weights=list(GENRES.values()), k=n)
    slots = "\n".join(f"{i}. {g}" for i, g in enumerate(genres, start=1))
    used = "\n".join(f"- {q}" for q in used_questions[-200:]) or "(none yet)"

    client = anthropic.Anthropic()
    reply = client.messages.create(
        model=CONFIG["pairs"]["draft_model"],
        max_tokens=8000,
        messages=[{"role": "user", "content": ASK.format(n=n, about=ABOUT_ME, used=used, slots=slots)}],
    )
    text = "".join(block.text for block in reply.content if block.type == "text")
    blocks = json.loads(text[text.index("["): text.rindex("]") + 1])
    if len(blocks) != n:
        print(f"asked for {n} blocks, got {len(blocks)}")
    return blocks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-n", type=int, default=CONFIG["pairs"]["per_day"], help="blocks in the new day file")
    parser.add_argument("--from-model", action="store_true", help="start the Kavi sections from the model's rewrite")
    args = parser.parse_args()

    if args.from_model:
        from voice_client import rewrite, server_is_up
        if not server_is_up():
            raise SystemExit("No model server on port 8080. Start it with ./serve.sh RUN_NAME, or leave out --from-model.")

    used = [p["question"] for path in day_files() for p in parse_day(path) if p["question"]]
    earlier = all_pairs()
    edited = sum(not p["unchanged"] for p in earlier)
    path = next_day_path()
    blocks = draft_blocks(args.n, used, seed=path.stem)

    for b in blocks:
        b["claude"] = b.pop("draft")
        b["start"] = rewrite(b["claude"]) if args.from_model else b["claude"]

    write_day(path, blocks, from_model=args.from_model)
    print(f"wrote {path} with {len(blocks)} blocks")
    print(f"so far: {len(earlier)} pairs from earlier days, {edited} of them edited")


if __name__ == "__main__":
    main()
