#!/usr/bin/env python3
"""Reliability of the measurement, without independent human raters.

The specification asks for inter-rater reliability (Cohen's kappa of 0.65
or more). This study has one human, so it reports three substitutes, each
answering a different question, alongside the human check:

  retest        Does the judge agree with itself? Every output that was
                scored is judged again by the same judge model into
                judgments_retest/, and issue verdicts are compared with the
                first pass. Low agreement means scores are partly noise.

  second-judge  Would a different rater agree? Every output is judged by a
                different model (default claude-fable-5-2) into
                judgments_<model>/. Agreement between two different model
                judges is the closest available stand-in for agreement
                between two raters. Two Claude models can share blind
                spots, so this is weaker evidence than independent humans.

  stability     Is the advisor's output stable? Compare scored runs of the
                same cases made separately (for example runs/dev_r1,
                runs/dev_r2, runs/dev_r3, each scored). Reports per-case
                recall across repeats and an intraclass correlation (one-way
                random effects, ICC(1)), for each condition.

    python -m study.reliability retest --runs runs/dev1 --cases cases_dev --profiles cases_dev/profiles
    python -m study.reliability second-judge --runs runs/dev1 --model claude-fable-5-2 --cases cases_dev --profiles cases_dev/profiles
    python -m study.reliability stability runs/dev_r1 runs/dev_r2 runs/dev_r3

Writes reliability_<mode>.json and .md in the (first) run folder. Run
retest and second-judge on the development set first to see the cost, then
on a sample of the study outputs if budget allows.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

from advisor.llm_client import AnthropicLLMClient, LLMClient
from study.common import DEFAULT_STUDY_MODEL
from study.judge import VERDICT_SCORE, judge_output
from study.profiles import load_profiles
from study.score_runs import output_text

LABELS = ["missed", "partial", "covered"]


def kappa(a: List[str], b: List[str]) -> Dict[str, float]:
    from sklearn.metrics import cohen_kappa_score
    if len(a) < 5:
        return {"n": len(a), "note": "too few verdicts"}
    out = {"n": len(a), "percent_agreement": float(np.mean([x == y for x, y in zip(a, b)]))}
    if len(set(a) | set(b)) > 1:
        out["cohens_kappa"] = float(cohen_kappa_score(a, b, labels=LABELS))
        out["weighted_kappa_linear"] = float(cohen_kappa_score(a, b, labels=LABELS, weights="linear"))
    return out


def _primary_verdicts(run_dir: Path) -> Dict[Tuple[str, str], Dict[str, str]]:
    out = {}
    for path in sorted((run_dir / "judgments").glob("*_*.json")):
        stem = path.stem
        case, _, cond = stem.rpartition("_")
        if cond not in ("A", "B", "C") or not case:
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "verdicts" not in data:
            continue
        out[(case, cond)] = {v["issue_id"]: v["verdict"] for v in data["verdicts"]}
    return out


def rejudge(run_dir: Path, cases_dir: Path, profiles_dir: Path, llm: LLMClient, tag: str, log=print):
    """Judge every already-scored output again into judgments_<tag>/ and
    compare issue verdicts with the primary judgments."""
    profiles = load_profiles(profiles_dir)
    primary = _primary_verdicts(run_dir)
    jdir = run_dir / f"judgments_{tag}"
    jdir.mkdir(exist_ok=True)
    first, second = [], []
    per_condition = defaultdict(lambda: ([], []))
    recall_pairs = []
    for (case, cond), verdicts in sorted(primary.items()):
        profile = profiles.get(case.split("__")[0])
        case_path = cases_dir / f"{case}.txt"
        text = output_text(run_dir, case, cond)
        if profile is None or not case_path.exists() or text is None:
            continue
        cache = jdir / f"{case}_{cond}.json"
        if cache.exists():
            again = {v["issue_id"]: v["verdict"] for v in json.loads(cache.read_text())["verdicts"]}
        else:
            try:
                result = judge_output(case_path.read_text(encoding="utf-8"), profile, text, llm)
            except Exception as exc:
                log(f"{case} {cond}: judge failed ({type(exc).__name__}: {exc})")
                continue
            cache.write_text(json.dumps(dict(asdict(result), judge_model=llm.model_name), indent=2), encoding="utf-8")
            again = {v.issue_id: v.verdict for v in result.verdicts}
        ids = [i for i in verdicts if i in again]
        first += [verdicts[i] for i in ids]
        second += [again[i] for i in ids]
        per_condition[cond][0].extend(verdicts[i] for i in ids)
        per_condition[cond][1].extend(again[i] for i in ids)
        if ids:
            recall_pairs.append((np.mean([VERDICT_SCORE[verdicts[i]] for i in ids]),
                                 np.mean([VERDICT_SCORE[again[i]] for i in ids])))
        log(f"{case} {cond}: {len(ids)} verdicts compared")
    res = {"mode": tag, "model": llm.model_name, "all": kappa(first, second),
           "by_condition": {c: kappa(a, b) for c, (a, b) in sorted(per_condition.items())},
           "outputs": len(recall_pairs)}
    if len(recall_pairs) >= 3:
        x, y = np.array(recall_pairs).T
        res["recall_correlation"] = float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else None
        res["mean_abs_recall_difference"] = float(np.mean(np.abs(x - y)))
    return res


def icc1(matrix: np.ndarray) -> float | None:
    """ICC(1): one-way random effects, single measurement. Rows are cases,
    columns are repeated runs."""
    n, k = matrix.shape
    if n < 2 or k < 2:
        return None
    grand = matrix.mean()
    msb = k * ((matrix.mean(axis=1) - grand) ** 2).sum() / (n - 1)
    msw = ((matrix - matrix.mean(axis=1, keepdims=True)) ** 2).sum() / (n * (k - 1))
    denom = msb + (k - 1) * msw
    return float((msb - msw) / denom) if denom > 0 else None


def stability(run_dirs: List[Path]):
    """Per condition: recall of each case in each repeated run."""
    by = defaultdict(dict)  # (cond) -> case -> [recall per run]
    for j, rd in enumerate(run_dirs):
        path = rd / "output_scores.csv"
        if not path.exists():
            raise SystemExit(f"{rd} has not been scored (no output_scores.csv)")
        with path.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("recall") in ("", "None", None):
                    continue
                by[r["condition"]].setdefault(r["case_id"], [None] * len(run_dirs))[j] = float(r["recall"])
    res = {"runs": [str(r) for r in run_dirs], "by_condition": {}}
    for cond, cases in sorted(by.items()):
        rows = [v for v in cases.values() if all(x is not None for x in v)]
        if not rows:
            continue
        m = np.array(rows)
        res["by_condition"][cond] = {
            "cases": len(rows),
            "mean_within_case_sd": float(m.std(axis=1, ddof=1).mean()) if m.shape[1] > 1 else None,
            "icc1": icc1(m),
        }
    return res


def to_markdown(res) -> str:
    def f(x, nd=2):
        return "n/a" if x is None else f"{x:.{nd}f}"
    if "by_condition" in res and "runs" in res:
        lines = ["# Run-to-run stability of the advisor", "", f"Runs compared: {', '.join(res['runs'])}.", "",
                 "| Condition | Cases | Mean within-case SD of recall | ICC(1) |", "|---|---|---|---|"]
        for c, r in res["by_condition"].items():
            lines.append(f"| {c} | {r['cases']} | {f(r['mean_within_case_sd'], 3)} | {f(r['icc1'])} |")
        lines += ["", "ICC near 1 means cases differ much more than repeated runs of the same case do, so a single "
                  "run per case is a fair measurement. Low ICC means the study's per-case scores are noisy."]
        return "\n".join(lines) + "\n"
    a = res["all"]
    title = "Judge test-retest agreement" if res["mode"] == "retest" else f"Agreement between two model judges ({res['model']})"
    lines = [f"# {title}", "", f"Outputs compared: {res['outputs']}. Issue verdicts: {a.get('n')}.", "",
             "| Scope | Verdicts | Agreement | Cohen's kappa | Linear-weighted kappa |", "|---|---|---|---|---|",
             f"| All | {a.get('n')} | {f(a.get('percent_agreement'))} | {f(a.get('cohens_kappa'))} | {f(a.get('weighted_kappa_linear'))} |"]
    for c, k in res["by_condition"].items():
        lines.append(f"| Condition {c} | {k.get('n')} | {f(k.get('percent_agreement'))} | {f(k.get('cohens_kappa'))} | "
                     f"{f(k.get('weighted_kappa_linear'))} |")
    if "recall_correlation" in res:
        lines += ["", f"Per-output recall: correlation {f(res['recall_correlation'])}, mean absolute difference "
                  f"{f(res['mean_abs_recall_difference'], 3)}."]
    lines += ["", "The specification's target for agreement between raters is kappa 0.65 or higher. Agreement "
              "between model judges is a substitute for, not equivalent to, agreement between independent humans."]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["retest", "second-judge", "stability"])
    ap.add_argument("runs_list", nargs="*", help="for stability: two or more scored run folders")
    ap.add_argument("--runs", help="run folder (retest, second-judge)")
    ap.add_argument("--cases", default="cases_clean")
    ap.add_argument("--profiles", default="study/profiles")
    ap.add_argument("--model", default="claude-fable-5-2", help="second judge model")
    a = ap.parse_args()
    if a.mode == "stability":
        dirs = [Path(p) for p in a.runs_list]
        if len(dirs) < 2:
            print("Give two or more scored run folders.")
            return 1
        res = stability(dirs)
        out = dirs[0]
    else:
        if not a.runs:
            print("--runs is required")
            return 1
        if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() != "anthropic":
            print("Mock mode cannot judge. Set ARISTOTLE_LLM_MODE=anthropic.")
            return 1
        model = (os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL) if a.mode == "retest" else a.model
        tag = "retest" if a.mode == "retest" else model
        res = rejudge(Path(a.runs), Path(a.cases), Path(a.profiles), AnthropicLLMClient(model=model), tag)
        out = Path(a.runs)
    name = a.mode.replace("-", "_")
    (out / f"reliability_{name}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    md = to_markdown(res)
    (out / f"reliability_{name}.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
