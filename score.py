"""Score the generated texts using sentence transformers and cosine similarity.

Produces meaning and style similarity scores for each generated text compared to the reference text.
Usage:
    python score.py science-v01  # averaged scores for all pairs in the document
    python score.py science_lr_1em3 <paragraph>  # scores for a single paragraph
"""

import argparse
from pathlib import Path
import markdown

from sentence_transformers import SentenceTransformer, util
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

runs = Path("runs")
run_subdirs = [d for d in runs.iterdir() if d.is_dir() and (d / "compare.md").exists()]
md_files = [d / "compare.md" for d in run_subdirs]

# accumulate scores for each run
accumulative_scores = {}

for md_file in md_files:
    run_name = md_file.parent.name
    print(f"Scoring {run_name}...")
    with open(md_file, "r") as f:
        md_content = f.read()

    html_content = markdown.markdown(md_content)
    paragraphs = [p for p in html_content.split("<p>") if p.strip()]

    model = SentenceTransformer("all-mpnet-base-v2")

    scores = []
    for i in range(0, len(paragraphs), 3):
        if i + 2 >= len(paragraphs):
            break
        claude_text = paragraphs[i].strip()
        model_text = paragraphs[i + 1].strip()
        mine_text = paragraphs[i + 2].strip()

        claude_embedding = model.encode(claude_text, convert_to_tensor=True)
        model_embedding = model.encode(model_text, convert_to_tensor=True)
        mine_embedding = model.encode(mine_text, convert_to_tensor=True)

        # Compare meaning of my text with Claude's and with the model's text. 
        meaning_score_mine_model = util.cos_sim(mine_embedding, model_embedding).item()
        meaning_score_mine_claude = util.cos_sim(mine_embedding, claude_embedding).item()
        meaning_score_model_claude = util.cos_sim(model_embedding, claude_embedding).item()

        # Compare styling of my text with Claude's and with the model's text. 
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        style_fit_mine_model = vec.fit_transform([mine_text, model_text])
        style_fit_mine_claude = vec.fit_transform([mine_text, claude_text])
        style_fit_model_claude = vec.fit_transform([model_text, claude_text])

        style_score_mine_model = cosine_similarity(style_fit_mine_model[0], style_fit_mine_model[1])[0][0]
        style_score_mine_claude = cosine_similarity(style_fit_mine_claude[0], style_fit_mine_claude[1])[0][0]
        style_score_model_claude = cosine_similarity(style_fit_model_claude[0], style_fit_model_claude[1])[0][0]


        scores.append((meaning_score_mine_model, meaning_score_mine_claude, meaning_score_model_claude, style_score_mine_model, style_score_mine_claude,
                       style_score_mine_model, style_score_mine_claude, style_score_model_claude))

    avg_meaning_score_mine_model = sum(s[0] for s in scores) / len(scores)
    avg_meaning_score_mine_claude = sum(s[1] for s in scores) / len(scores)
    avg_meaning_score_model_claude = sum(s[2] for s in scores) / len(scores)

    avg_styling_score_mine_model = sum(s[4] for s in scores) / len(scores)
    avg_styling_score_mine_claude = sum(s[5] for s in scores) / len(scores)
    avg_styling_score_model_claude = sum(s[6] for s in scores) / len(scores)

    print(f"Average similarity scores for {run_name}:")
    print(f"(meaning) Mine vs model: {avg_meaning_score_model:.4f}")
    print(f"(meaning) Mine vs Claude: {avg_meaning_score_claude:.4f}")
    print(f"(styling) Mine vs model: {avg_styling_score_model:.4f}")
    print(f"(styling) Mine vs Claude: {avg_styling_score_claude:.4f}\n")

    accumulative_scores[run_name] = {
        "avg_meaning_score_model": avg_meaning_score_model,
        "avg_meaning_score_claude": avg_meaning_score_claude,
        "avg_styling_score_model": avg_styling_score_model,
        "avg_styling_score_claude": avg_styling_score_claude
    }
