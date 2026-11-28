#!/usr/bin/env python3
"""Make a human-check packet so the researcher can rate a sample of the
judge's decisions, and later measure agreement with the judge.

    python -m study.human_check --runs runs/study1 --outputs 8

Picks a random sample of scored outputs and writes, inside the run folder:
    human_check/outputs/<code>.txt   the case, then the advice exactly as the judge saw it
    human_check/ratings.csv          one row per expert issue: fill in human_verdict
    human_check/key.csv              which system wrote each output, and the judge's verdict

Codes are random, so the condition is not in the file names. Do not open
key.csv until every rating is filled in. analyze.py then reports Cohen's
kappa between your verdicts and the judge's.

This is not a blind independent rating: the researcher built the system
and can recognize its format. It checks whether the judge scores the way a
careful human would, which is the best available substitute without
independent raters.
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from pathlib import Path

from study.profiles import load_profiles
from study.score_runs import output_text

ROOT = Path(__file__).resolve().parent.parent


def make_packet(run_dir, profiles_dir, cases_dir, n_outputs=8, seed=7):
    run_dir = Path(run_dir)
    with (run_dir / "issue_scores.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    outputs = sorted({(r["case_id"], r["condition"]) for r in rows})
    rng = random.Random(seed)
    chosen = rng.sample(outputs, min(n_outputs, len(outputs)))
    profiles = load_profiles(profiles_dir)
    out = run_dir / "human_check"
    (out / "outputs").mkdir(parents=True, exist_ok=True)
    codes = rng.sample(range(100, 1000), len(chosen))
    ratings, key = [], []
    for (case_id, condition), code in zip(chosen, codes):
        code = f"R{code}"
        profile = profiles[case_id.split("__")[0]]
        case_text = (Path(cases_dir) / f"{case_id}.txt").read_text(encoding="utf-8")
        (out / "outputs" / f"{code}.txt").write_text(
            f"CASE {case_id}\n\n{case_text.strip()}\n\n{'=' * 70}\nADVICE {code}\n\n"
            f"{output_text(run_dir, case_id, condition)}\n", encoding="utf-8")
        for r in rows:
            if r["case_id"] == case_id and r["condition"] == condition:
                issue = next(i for i in profile.issues if i.id == r["issue_id"])
                item = f"{code}-{r['issue_id'].split('-')[-1]}"
                ratings.append({"item_code": item, "output_file": f"outputs/{code}.txt",
                                "issue": issue.statement, "human_verdict": "", "notes": ""})
                key.append({"item_code": item, "case_id": case_id, "condition": condition,
                            "issue_id": r["issue_id"], "judge_verdict": r["verdict"]})
    rng.shuffle(ratings)
    for name, data in (("ratings.csv", ratings), ("key.csv", key)):
        with (out / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0].keys()))
            w.writeheader()
            w.writerows(data)
    return len(chosen), len(ratings)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", required=True)
    parser.add_argument("--outputs", type=int, default=8, help="how many outputs to sample")
    parser.add_argument("--profiles", default=str(ROOT / "study" / "profiles"))
    parser.add_argument("--cases", default=str(ROOT / "cases_clean"))
    args = parser.parse_args()
    n_out, n_items = make_packet(args.runs, args.profiles, args.cases, args.outputs)
    print(f"{n_out} outputs, {n_items} issue ratings to make. Open human_check/ratings.csv and, for "
          "each row, read the output file and write covered, partial or missed in human_verdict.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
