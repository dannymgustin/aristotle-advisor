#!/usr/bin/env python3
"""Do the eight dimensions say different things? (exploratory, no model call)

    python -m study.redundancy --runs runs/study1

The architecture's claim is that separate dimensions surface different
considerations. If the dimension analyses mostly repeat each other, the
architecture adds length rather than coverage, which matters for reading
any recall advantage (RQ2). For every Condition B memorandum this computes
the TF-IDF cosine similarity between each pair of dimension analyses
(sources lists and ids removed), then averages over memoranda.

Lexical similarity is a rough proxy: two sections can use the same words
for different points, or different words for the same point. Report it as
a descriptive check alongside the judge's per-dimension recall.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from advisor.memorandum import DIMENSION_ELEMENT_ORDER, DIMENSION_TO_ELEMENT_TITLE

TITLES = [DIMENSION_TO_ELEMENT_TITLE[d] for d in DIMENSION_ELEMENT_ORDER]


def _clean(body: str) -> str:
    body = body.split("\n\nSources cited in this analysis:")[0]
    return re.sub(r"\[[a-z0-9][a-z0-9\-]{6,}\]", "", body)


def memo_similarity(memo: dict):
    texts = {s["title"]: _clean(s["body"]) for s in memo["sections"] if s["title"] in TITLES}
    names = [t for t in TITLES if t in texts and texts[t].strip()]
    if len(names) < 2:
        return None
    vec = TfidfVectorizer(stop_words="english").fit_transform([texts[n] for n in names])
    sim = cosine_similarity(vec)
    return {(a, b): float(sim[i, j]) for (i, a), (j, b) in itertools.combinations(enumerate(names), 2)}


def analyze_runs(run_dir: Path):
    per_pair = {}
    memos = 0
    for path in sorted(Path(run_dir).glob("*/B_aristotle.json")):
        sims = memo_similarity(json.loads(path.read_text(encoding="utf-8")))
        if sims is None:
            continue
        memos += 1
        for pair, v in sims.items():
            per_pair.setdefault(pair, []).append(v)
    if not memos:
        return None
    means = {pair: float(np.mean(v)) for pair, v in per_pair.items()}
    ranked = sorted(means.items(), key=lambda kv: kv[1], reverse=True)
    return {"memoranda": memos, "mean_pairwise_similarity": float(np.mean(list(means.values()))),
            "most_similar": [{"pair": list(p), "similarity": v} for p, v in ranked[:5]],
            "least_similar": [{"pair": list(p), "similarity": v} for p, v in ranked[-3:]]}


def to_markdown(res) -> str:
    if not res:
        return "No Condition B memoranda found.\n"
    lines = ["# Overlap between dimension analyses (exploratory)", "",
             f"{res['memoranda']} memoranda. Mean TF-IDF cosine similarity between pairs of dimension analyses: "
             f"{res['mean_pairwise_similarity']:.2f} (0 = no shared vocabulary, 1 = identical).", "",
             "| Most similar pairs | Similarity |", "|---|---|"]
    lines += [f"| {r['pair'][0]} / {r['pair'][1]} | {r['similarity']:.2f} |" for r in res["most_similar"]]
    lines += ["", "High similarity for a pair suggests the two dimensions repeat each other on these cases; "
              "check those sections by hand before concluding that either adds distinct value."]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", required=True)
    a = ap.parse_args()
    res = analyze_runs(Path(a.runs))
    md = to_markdown(res)
    (Path(a.runs) / "redundancy.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
