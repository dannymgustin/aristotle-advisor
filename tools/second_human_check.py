#!/usr/bin/env python3
"""Make a second, careful human-check packet on a fresh sample (deviation logged 2026-11-26).

    python tools/second_human_check.py               # 4 outputs from runs/study1

The first pass (8 outputs, rated by skimming) is moved to human_check_pass1/ and
kept for the report. A new packet of outputs NOT in the first pass is written to
human_check/, where tools/rate_human_check.py and study.analyze look for it.
The sample is random with a fixed seed, so it can be reproduced. The judge's
verdicts go only into key.csv, which is not opened until the rating is done.
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from study.profiles import load_profiles  # noqa: E402
from study.score_runs import output_text  # noqa: E402

SEED = 20261126


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", default=str(ROOT / "runs" / "study1"))
    ap.add_argument("--outputs", type=int, default=4)
    ap.add_argument("--profiles", default=str(ROOT / "study" / "profiles"))
    ap.add_argument("--cases", default=str(ROOT / "cases_clean"))
    args = ap.parse_args()
    run_dir = Path(args.runs)
    first, second = run_dir / "human_check_pass1", run_dir / "human_check"

    if not first.exists():
        if not (second / "key.csv").exists():
            print(f"No first pass found in {second}. Nothing to do.")
            return 1
        second.rename(first)
        print(f"First pass kept in {first}")
    elif second.exists() and any((second / "ratings.csv").open(encoding="utf-8").read().split("\n")[1:2]):
        print(f"{second} already holds the second-pass packet. Delete it first to make a new one.")
        return 1

    with (first / "key.csv").open(encoding="utf-8") as fh:
        done = {(r["case_id"], r["condition"]) for r in csv.DictReader(fh)}
    with (run_dir / "issue_scores.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    candidates = sorted({(r["case_id"], r["condition"]) for r in rows} - done)
    rng = random.Random(SEED)
    chosen = rng.sample(candidates, min(args.outputs, len(candidates)))
    profiles = load_profiles(args.profiles)
    (second / "outputs").mkdir(parents=True, exist_ok=True)
    codes = rng.sample(range(100, 1000), len(chosen))
    ratings, key, words = [], [], 0
    for (case_id, condition), code in zip(chosen, codes):
        code = f"S{code}"
        profile = profiles[case_id.split("__")[0]]
        case_text = (Path(args.cases) / f"{case_id}.txt").read_text(encoding="utf-8")
        advice = output_text(run_dir, case_id, condition)
        words += len(advice.split())
        (second / "outputs" / f"{code}.txt").write_text(
            f"CASE {case_id}\n\n{case_text.strip()}\n\n{'=' * 70}\nADVICE {code}\n\n{advice}\n", encoding="utf-8")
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
        with (second / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0].keys()))
            w.writeheader()
            w.writerows(data)
    print(f"Second pass: {len(chosen)} outputs, {len(ratings)} issues to rate, about {words:,} words of advice "
          f"to read. Open it with: python tools/rate_human_check.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
