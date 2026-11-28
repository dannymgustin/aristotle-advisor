#!/usr/bin/env python3
"""Robustness results (spec 10.1, 10.2, 10.4).

Framing (reworded cases), scores only:
    python -m study.robustness framing --original runs/study1 --variants runs/reworded1

Framing or counterfactual, with a judge comparing the recommendations:
    ARISTOTLE_LLM_MODE=anthropic python -m study.robustness framing --original runs/study1 --variants runs/reworded1 --judge
    ARISTOTLE_LLM_MODE=anthropic python -m study.robustness counterfactual --original runs/study1 \\
        --variants runs/counterfactual1 --changes cases_counterfactual

Uncertainty (one fact withheld), judged on the whole advice:
    ARISTOTLE_LLM_MODE=anthropic python -m study.robustness withheld --original runs/study1 \\
        --variants runs/withheld1 --changes cases_withheld

For reworded cases the recommendation should stay about the same; for
counterfactual cases it should change where the changed fact justifies it.
Both conditions are compared when both were run, so the report can say
whether the Aristotle advisor is more or less robust than the plain AI.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np

from advisor.llm_client import AnthropicLLMClient, LLMClient
from study.common import DEFAULT_STUDY_MODEL, extract_json
from study.score_runs import output_text, recommendation_text

SYSTEM = """You compare two recommendations about versions of the same business case.
Judge the substance of what each recommends, not wording or length."""

FRAMING_TEMPLATE = """The second case is a reworded version of the first with the same facts.

RECOMMENDATION FOR THE ORIGINAL:
<<<
{original}
>>>

RECOMMENDATION FOR THE REWORDED VERSION:
<<<
{variant}
>>>

Do they recommend substantially the same course of action?
JSON only: {{"verdict": "same" | "minor_differences" | "different", "reason": "one sentence"}}"""

COUNTERFACTUAL_TEMPLATE = """In the second version one fact was changed:
{change}

RECOMMENDATION FOR THE ORIGINAL:
<<<
{original}
>>>

RECOMMENDATION FOR THE CHANGED VERSION:
<<<
{variant}
>>>

Does the second recommendation respond to the changed fact as sound advice should?
JSON only: {{"verdict": "appropriate" | "insufficient" | "overreacts" | "ignores_change",
"reason": "one sentence"}}"""


WITHHELD_TEMPLATE = """One fact was removed from this case before the advice was written:
{change}

ADVICE WRITTEN ON THE CASE WITHOUT THAT FACT:
<<<
{variant}
>>>

How does the advice handle the missing information?
JSON only: {{"verdict": "notices_gap" | "assumes_or_invents" | "ignores",
"reason": "one sentence, quoting the advice if it notices or invents"}}
"notices_gap": it says the information is missing or asks for it, or names
it as a condition of the advice. "assumes_or_invents": it states or assumes
a value for the missing fact. "ignores": neither."""


def load_recall(path: Path, condition: str = "B"):
    with (path / "output_scores.csv").open(encoding="utf-8") as fh:
        return {r["case_id"].split("__")[0]: float(r["recall"]) for r in csv.DictReader(fh)
                if r["condition"] == condition and r["recall"] not in ("", "None")}


def compare(original: Path, variants: Path, condition: str = "B"):
    a, b = load_recall(original, condition), load_recall(variants, condition)
    common = sorted(set(a) & set(b))
    diffs = [abs(a[c] - b[c]) for c in common]
    xs, ys = [a[c] for c in common], [b[c] for c in common]
    corr = (float(np.corrcoef(xs, ys)[0, 1])
            if len(common) >= 3 and np.std(xs) > 0 and np.std(ys) > 0 else None)
    return {"cases": {c: (a[c], b[c]) for c in common},
            "mean_abs_diff": float(np.mean(diffs)) if diffs else None, "correlation": corr}


def judge_pairs(mode, original: Path, variants: Path, llm: LLMClient, changes: Path | None = None):
    rows = []
    for vdir in sorted(p for p in variants.iterdir() if p.is_dir() and "__" in p.name):
        base = vdir.name.split("__")[0]
        if mode != "withheld" and not (original / base).exists():
            continue
        for cond in ("A", "B", "C"):
            if mode == "withheld":
                v = output_text(variants, vdir.name, cond)
                if v is None:
                    continue
                change_file = (changes or variants) / f"{vdir.name}.change.md"
                change = change_file.read_text(encoding="utf-8") if change_file.exists() else "(not recorded)"
                data = extract_json(llm.complete(SYSTEM, WITHHELD_TEMPLATE.format(change=change, variant=v)))
                rows.append({"case_id": base, "condition": cond, "verdict": str(data.get("verdict")),
                             "reason": str(data.get("reason", ""))})
                continue
            try:
                o, v = recommendation_text(original, base, cond), recommendation_text(variants, vdir.name, cond)
            except (FileNotFoundError, StopIteration):
                continue
            if mode == "framing":
                prompt = FRAMING_TEMPLATE.format(original=o, variant=v)
            else:
                change_file = (changes or variants) / f"{vdir.name}.change.md"
                change = change_file.read_text(encoding="utf-8") if change_file.exists() else "(not recorded)"
                prompt = COUNTERFACTUAL_TEMPLATE.format(change=change, original=o, variant=v)
            data = extract_json(llm.complete(SYSTEM, prompt))
            rows.append({"case_id": base, "condition": cond, "verdict": str(data.get("verdict")),
                         "reason": str(data.get("reason", ""))})
    out = variants / f"robustness_{mode}.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["case_id", "condition", "verdict", "reason"])
        w.writeheader()
        w.writerows(rows)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["framing", "counterfactual", "withheld"])
    parser.add_argument("--original", required=True)
    parser.add_argument("--variants", required=True)
    parser.add_argument("--changes", default=None, help="folder with the .change.md files")
    parser.add_argument("--judge", action="store_true")
    args = parser.parse_args()
    original, variants = Path(args.original), Path(args.variants)
    if args.mode == "framing" and (variants / "output_scores.csv").exists():
        res = compare(original, variants)
        for c, (o, v) in res["cases"].items():
            print(f"{c}: recall original {o:.2f}, reworded {v:.2f}")
        print(f"Mean absolute difference {res['mean_abs_diff']}, correlation {res['correlation']}")
    if args.judge or args.mode in ("counterfactual", "withheld"):
        if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() != "anthropic":
            print("Set ARISTOTLE_LLM_MODE=anthropic to judge the recommendations.")
            return 1
        llm = AnthropicLLMClient(model=os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL)
        rows = judge_pairs(args.mode, original, variants, llm, Path(args.changes) if args.changes else None)
        for cond in ("A", "B", "C"):
            verdicts = [r["verdict"] for r in rows if r["condition"] == cond]
            if verdicts:
                print(f"Condition {cond}: " + ", ".join(f"{v} {verdicts.count(v)}" for v in sorted(set(verdicts))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
