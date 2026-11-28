#!/usr/bin/env python3
"""Score every output in a batch-run folder against the expert profiles.

    python -m study.score_runs --runs runs/study1
    ARISTOTLE_LLM_MODE=anthropic python -m study.score_runs --runs runs/study1

Writes, inside the run folder:
    judgments/<case>_<A|B>.json   the judge's full answer for each output (for audit)
    issue_scores.csv              one row per case x condition x expert issue
    output_scores.csv             one row per case x condition
Already-scored outputs are skipped, so an interrupted scoring run resumes.

Draft profiles are scored too, but every row records the profile status;
analyze.py reports verified profiles as the main result.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import os
import sys
from dataclasses import asdict
from pathlib import Path

from advisor.llm_client import AnthropicLLMClient, LLMClient, MockLLMClient
from study.common import DEFAULT_STUDY_MODEL, text_for_judging_a, text_for_judging_b
from knowledge_base.loader import load_all
from knowledge_base.retriever import KnowledgeRetriever
from study.fidelity_judge import fidelity_score, judge_fidelity
from study.judge import IssueVerdict, JudgeResult, judge_agreement, judge_output
from study.profiles import load_profiles

ROOT = Path(__file__).resolve().parent.parent
ISSUE_FIELDS = ["case_id", "condition", "issue_id", "dimension", "salience", "explicit",
                "profile_status", "verdict", "raw_verdict", "evidence_found"]
OUTPUT_FIELDS = ["case_id", "condition", "profile_status", "n_issues", "recall", "core_recall",
                 "explicit_recall", "precision", "n_raised_points", "reasoning_quality",
                 "uncertainty_handling", "unsupported_claims", "source_fidelity", "n_citations_judged",
                 "decision_agreement", "judge_problems", "judge_model"]
FIDELITY_FIELDS = ["case_id", "dimension", "entry_id", "tradition", "use", "quote_handling", "reason"]


def output_text(run_dir: Path, case_id: str, condition: str):
    case_dir = run_dir / case_id
    if condition in ("A", "C"):
        path = case_dir / ("A_baseline.txt" if condition == "A" else "C_structured.txt")
        return text_for_judging_a(path.read_text(encoding="utf-8")) if path.exists() else None
    path = case_dir / "B_aristotle.json"
    return text_for_judging_b(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else None


def _load_cached(path: Path) -> JudgeResult:
    d = json.loads(path.read_text(encoding="utf-8"))
    return JudgeResult([IssueVerdict(**v) for v in d["verdicts"]], d["reasoning_quality"],
                       d["unsupported_claims"], d["problems"], d.get("raised_points", []),
                       d.get("uncertainty_handling"))


def recommendation_text(run_dir: Path, case_id: str, condition: str) -> str:
    """What the system recommends: the advisory lean for B, the whole
    answer for A (the baseline has no separate recommendation section)."""
    if condition == "B":
        memo = json.loads((run_dir / case_id / "B_aristotle.json").read_text(encoding="utf-8"))
        return next(s["body"] for s in memo["sections"] if s["title"].startswith("Advisory Lean"))
    if condition == "C":
        # The structured baseline has an Advisory Lean heading; use the whole
        # text if the heading cannot be found.
        text = (run_dir / case_id / "C_structured.txt").read_text(encoding="utf-8")
        m = re.search(r"(?im)^\s*(?:10\.\s*)?advisory lean\b.*$", text)
        if m:
            end = re.search(r"(?im)^\s*(?:11\.\s*)?strongest dissenting case\b", text[m.end():])
            return text[m.start(): m.end() + (end.start() if end else len(text))]
        return text
    return (run_dir / case_id / "A_baseline.txt").read_text(encoding="utf-8")


def _cached_json(path: Path, force: bool, make):
    if path.exists() and not force:
        return json.loads(path.read_text(encoding="utf-8"))
    value = make()
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")
    return value


def score_runs(run_dir, profiles_dir, cases_dir, llm: LLMClient, force=False, log=print):
    run_dir = Path(run_dir)
    profiles = load_profiles(profiles_dir)
    jdir = run_dir / "judgments"
    jdir.mkdir(exist_ok=True)
    retriever = KnowledgeRetriever(load_all())
    issue_rows, output_rows, fidelity_rows = [], [], []
    case_ids = sorted(p.name for p in run_dir.iterdir()
                      if p.is_dir() and p.name not in ("judgments", "human_check"))
    for case_id in case_ids:
        # A robustness variant such as "264105__reworded" is scored against
        # the original case's profile.
        profile = profiles.get(case_id.split("__")[0])
        case_path = Path(cases_dir) / f"{case_id}.txt"
        if profile is None or not case_path.exists():
            log(f"{case_id}: no profile or no case text, skipped")
            continue
        case_text = case_path.read_text(encoding="utf-8")
        for condition in ("A", "B", "C"):
            text = output_text(run_dir, case_id, condition)
            if text is None:
                log(f"{case_id} {condition}: no output, skipped")
                continue
            cache = jdir / f"{case_id}_{condition}.json"
            if cache.exists() and not force:
                result, model = _load_cached(cache), json.loads(cache.read_text())["judge_model"]
            else:
                try:
                    result = judge_output(case_text, profile, text, llm)
                except Exception as exc:
                    log(f"{case_id} {condition}: judge FAILED ({type(exc).__name__}: {exc})")
                    continue
                model = llm.model_name
                cache.write_text(json.dumps(dict(asdict(result), judge_model=model), indent=2), encoding="utf-8")
            agreement = {"agreement": "no expert position"}
            if profile.expert_disposition:
                try:
                    agreement = _cached_json(jdir / f"{case_id}_{condition}_agreement.json", force,
                                             lambda: judge_agreement(recommendation_text(run_dir, case_id, condition),
                                                                     profile.expert_disposition, llm))
                except Exception as exc:
                    log(f"{case_id} {condition}: agreement check FAILED ({exc})")
                    agreement = {"agreement": "error"}
            fidelity = None
            n_cit = 0
            if condition == "B":
                try:
                    memo = json.loads((run_dir / case_id / "B_aristotle.json").read_text(encoding="utf-8"))
                    rows = _cached_json(jdir / f"{case_id}_B_fidelity.json", force,
                                        lambda: judge_fidelity(memo, retriever, llm))
                    fidelity_rows += [dict(case_id=case_id, **r) for r in rows]
                    fidelity = fidelity_score(rows)
                    n_cit = sum(1 for r in rows if r["use"] != "unjudged")
                except Exception as exc:
                    log(f"{case_id} B: fidelity check FAILED ({exc})")
            issues = {i.id: i for i in profile.issues}
            core = {i.id for i in profile.issues if i.salience == "core"}
            explicit = {i.id for i in profile.issues if i.explicit}
            for v in result.verdicts:
                i = issues[v.issue_id]
                issue_rows.append(dict(case_id=case_id, condition=condition, issue_id=v.issue_id,
                                       dimension=i.dimension, salience=i.salience, explicit=i.explicit,
                                       profile_status=profile.status, verdict=v.verdict,
                                       raw_verdict=v.raw_verdict, evidence_found=v.evidence_found))
            output_rows.append(dict(case_id=case_id, condition=condition, profile_status=profile.status,
                                    n_issues=len(result.verdicts), recall=result.recall(),
                                    core_recall=result.recall(core) if core else None,
                                    explicit_recall=result.recall(explicit) if explicit else None,
                                    precision=result.precision, n_raised_points=len(result.raised_points),
                                    reasoning_quality=result.reasoning_quality,
                                    uncertainty_handling=result.uncertainty_handling,
                                    unsupported_claims=len(result.unsupported_claims),
                                    source_fidelity=fidelity, n_citations_judged=n_cit,
                                    decision_agreement=agreement.get("agreement"),
                                    judge_problems=len(result.problems), judge_model=model))
            log(f"{case_id} {condition}: recall {result.recall():.2f}"
                + (f" ({len(result.problems)} judge problems)" if result.problems else ""))
    for name, fields, rows in (("issue_scores.csv", ISSUE_FIELDS, issue_rows),
                               ("output_scores.csv", OUTPUT_FIELDS, output_rows),
                               ("citation_fidelity.csv", FIDELITY_FIELDS, fidelity_rows)):
        with (run_dir / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
    return issue_rows, output_rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", required=True)
    parser.add_argument("--profiles", default=str(ROOT / "study" / "profiles"))
    parser.add_argument("--cases", default=str(ROOT / "cases_clean"))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() == "anthropic":
        llm = AnthropicLLMClient(model=os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL)
    else:
        print("Mock mode cannot score. Set ARISTOTLE_LLM_MODE=anthropic.")
        return 1
    _, outputs = score_runs(args.runs, args.profiles, args.cases, llm, force=args.force)
    u = llm.usage()
    print(f"{len(outputs)} outputs scored. [{u['calls']} new judge calls, estimated cost "
          f"{'unknown' if u['estimated_cost_usd'] is None else '$%.2f' % u['estimated_cost_usd']}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
