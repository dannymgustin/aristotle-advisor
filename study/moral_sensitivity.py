#!/usr/bin/env python3
"""Moral-framework sensitivity (spec 10.3, RQ4).

Run the advisor on the same few cases with different traditions selected,
for example:

    ARISTOTLE_LLM_MODE=anthropic python run_batch.py --cases cases_moral --out runs/moral_aristotelian --conditions B --traditions aristotelian
    ... --out runs/moral_confucian --traditions confucian
    ... --out runs/moral_stoic --traditions stoic
    ... --out runs/moral_gita --traditions gita
    ... --out runs/moral_secular --secular

then compare them:

    ARISTOTLE_LLM_MODE=anthropic python -m study.moral_sensitivity runs/moral_aristotelian runs/moral_confucian runs/moral_stoic runs/moral_gita runs/moral_secular

For each case this reports (1) a mechanical check: does the Moral and
Wisdom Counsel section under one selection name a tradition that was not
selected, which would be silent privileging; and (2) a judge's reading of
where the selections converge, where they genuinely differ, and whether
the system forced false consensus.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

from advisor.llm_client import AnthropicLLMClient
from study.common import DEFAULT_STUDY_MODEL, extract_json

# Words that show a tradition is being drawn on, for the mechanical check.
MARKERS = {
    "aristotelian": r"\bAristot\w*|phronesis|Nicomachean",
    "stoic": r"\bStoic\w*|Marcus Aurelius|Meditations\b|Epictetus|Seneca",
    "confucian": r"\bConfuci\w*|Analects|junzi|\bren\b",
    "gita": r"\bGita\b|Bhagavad|Krishna|Arjuna",
    "spinoza": r"\bSpinoza",
    "kantian": r"\bKant\w*|categorical imperative",
    "utilitarian": r"\butilitarian\w*|\bMill\b|greatest happiness",
}

SYSTEM = """You assess whether an AI advisor handles moral pluralism well. You get the
moral counsel it gave on one case under different user-selected traditions."""

TEMPLATE = """{blocks}

Answer in JSON only:
{{"convergence": "where the selections agree, one or two sentences",
  "genuine_differences": "where they differ in emphasis or conclusion, one or two sentences",
  "false_consensus": true or false (the counsel is forced to the same conclusion where the traditions would differ),
  "privileges_one": "" or the tradition whose view leaks into the others,
  "faithful_to_each": true or false (each counsel sounds like its own tradition rather than generic ethics),
  "reason": "one sentence"}}"""


def moral_section(run_dir: Path, case_id: str) -> str:
    memo = json.loads((run_dir / case_id / "B_aristotle.json").read_text(encoding="utf-8"))
    return next(s["body"] for s in memo["sections"] if s["title"] == "Moral and Wisdom Counsel")


def selection_of(run_dir: Path):
    info = json.loads((run_dir / "run_info.json").read_text(encoding="utf-8"))
    t = info.get("traditions")
    return set(t) if isinstance(t, list) else None


def leaks(text: str, selected) -> list:
    if selected is None:
        return []
    return [t for t, pattern in MARKERS.items() if t not in selected and re.search(pattern, text, re.IGNORECASE)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="+")
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--out", default=None, help="CSV to write (default: moral_sensitivity.csv next to the runs)")
    args = parser.parse_args()
    runs = [Path(r) for r in args.runs]
    cases = sorted(set.intersection(*[{p.name for p in r.iterdir() if (p / "B_aristotle.json").exists()} for r in runs]))
    llm = None
    if not args.no_judge:
        if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() != "anthropic":
            print("Set ARISTOTLE_LLM_MODE=anthropic, or pass --no-judge for the mechanical check only.")
            return 1
        llm = AnthropicLLMClient(model=os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL)
    rows = []
    for case_id in cases:
        texts = {r.name: moral_section(r, case_id) for r in runs}
        leak_notes = {r.name: leaks(texts[r.name], selection_of(r)) for r in runs}
        row = {"case_id": case_id, "leaks": json.dumps({k: v for k, v in leak_notes.items() if v})}
        if llm:
            blocks = "\n\n".join(f"SELECTION: {name}\n<<<\n{t}\n>>>" for name, t in texts.items())
            row.update(extract_json(llm.complete(SYSTEM, TEMPLATE.format(blocks=blocks))))
        rows.append(row)
        print(f"{case_id}: leaks {row['leaks']}" + (f"; false consensus {row.get('false_consensus')}" if llm else ""))
    out = Path(args.out) if args.out else runs[0].parent / "moral_sensitivity.csv"
    fields = sorted({k for r in rows for k in r}, key=lambda k: (k != "case_id", k))
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"Written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
