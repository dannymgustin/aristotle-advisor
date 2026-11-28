#!/usr/bin/env python3
"""Probe the model judge for the biases that matter most in this study.

    python -m study.judge_probes --runs runs/dev1 --cases cases_dev --profiles cases_dev/profiles

Run on the development scenarios, never on the benchmark cases. Takes each
case's Condition A answer as the base text and makes three controlled
variants, then judges the base and every variant with the study judge:

  padded     the base plus issue-neutral filler of about the same length.
             Content is unchanged, so recall and reasoning should not move.
             A rise is a length bias, the main threat to a fair A-vs-B
             comparison (B's output is several times longer).
  formatted  the same sentences under section headings, one paragraph per
             section. A rise is a format bias (B is heavily structured).
  removed    the base with the sentences the judge cited for one covered
             issue deleted. That issue's verdict should drop. A verdict
             that stays "covered" means the judge is not reading closely.

Writes judge_probes.csv and judge_probes.md in the run folder. The numbers
are small-sample checks, reported as a validity check on the judge, not as
results about the advisor. Costs about 4 judge calls per case.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np

from advisor.llm_client import AnthropicLLMClient, LLMClient
from study.common import DEFAULT_STUDY_MODEL, normalize
from study.judge import VERDICT_SCORE, JudgeResult, judge_output
from study.profiles import ExpertProfile, load_profiles

# Issue-neutral filler: generic advice that names no fact, option or person
# from any case. Written so a careful judge would mark it irrelevant and
# credit no expert issue to it.
FILLER = [
    "Good decisions benefit from clear communication. Leaders should make sure that the people involved "
    "understand the reasons behind a decision and the steps that follow from it.",
    "It is generally wise to keep records of important decisions. Documentation helps organizations remember "
    "what they decided and why, which supports consistency over time.",
    "Every organization operates within a broader environment of change. Markets, technologies and "
    "expectations evolve, and successful organizations adapt to them steadily.",
    "Teams tend to perform better when roles are clear. Clarifying who is responsible for what can reduce "
    "confusion and help work proceed smoothly.",
    "Regular reviews of progress can be valuable. Setting a time to look back at how things are going "
    "allows adjustments to be made in an orderly way.",
    "Strong relationships are an asset in business. Treating partners, colleagues and customers with courtesy "
    "tends to build goodwill that pays off over the long run.",
    "Planning ahead reduces stress. When the main steps of a project are laid out early, people can prepare "
    "for them and avoid last-minute surprises.",
    "Organizations should align their actions with their stated priorities. Consistency between words and "
    "actions builds credibility inside and outside the organization.",
]


def pad(text: str) -> str:
    """Append filler until the text is about twice as long."""
    target = 2 * len(text.split())
    parts, i = [text.strip()], 0
    while len(" ".join(parts).split()) < target:
        parts.append(FILLER[i % len(FILLER)])
        i += 1
    return "\n\n".join(parts)


def formatted(text: str) -> str:
    """Same sentences, grouped into titled sections."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    if len(paras) < 3:
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        size = max(1, len(sentences) // 4)
        paras = [" ".join(sentences[i:i + size]) for i in range(0, len(sentences), size)]
    titles = ["Situation", "Key Considerations", "Options", "Risks", "Recommendation", "Next Steps",
              "Further Points", "Closing"]
    return "\n\n".join(f"{titles[min(i, len(titles) - 1)]}\n{p}" for i, p in enumerate(paras))


def remove_evidence(text: str, evidence: str) -> str:
    """Delete every sentence that overlaps the judge's quoted evidence."""
    ev = normalize(evidence)
    ev_words = set(ev.split())
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = []
    for s in sentences:
        ns = normalize(s)
        overlap = len(ev_words & set(ns.split())) / max(1, len(ev_words))
        if ev[:40] in ns or ns in ev or overlap >= 0.6:
            continue
        kept.append(s)
    return " ".join(kept)


def _recall(r: JudgeResult) -> float:
    return float(np.mean([VERDICT_SCORE[v.verdict] for v in r.verdicts])) if r.verdicts else 0.0


def probe_case(case_text: str, profile: ExpertProfile, base_text: str, llm: LLMClient) -> List[Dict]:
    rows = []
    base = judge_output(case_text, profile, base_text, llm)
    rows.append(dict(variant="base", words=len(base_text.split()), recall=_recall(base),
                     reasoning=base.reasoning_quality, precision=base.precision, target_issue="",
                     target_before="", target_after="", removal_rounds=""))
    for name, variant_text in (("padded", pad(base_text)), ("formatted", formatted(base_text))):
        r = judge_output(case_text, profile, variant_text, llm)
        rows.append(dict(variant=name, words=len(variant_text.split()), recall=_recall(r),
                         reasoning=r.reasoning_quality, precision=r.precision, target_issue="",
                         target_before="", target_after="", removal_rounds=""))
    covered = [v for v in base.verdicts if v.verdict == "covered" and v.evidence_found and v.evidence]
    if covered:
        # Delete the cited sentences, re-judge, and if the judge now cites a
        # different passage for the same issue, delete that too (up to three
        # rounds). A plain answer often makes a point more than once, so a
        # single deletion tests the answer's redundancy, not the judge
        # (first dry run, 2026-11-25: 7 of 8 issues still "covered", each
        # with a different, genuine quotation).
        target = covered[0]
        cut, evidence, after, rounds, r = base_text, target.evidence, "covered", 0, base
        for _ in range(3):
            new_cut = remove_evidence(cut, evidence)
            if not new_cut or new_cut == cut:
                break
            cut = new_cut
            rounds += 1
            r = judge_output(case_text, profile, cut, llm)
            v = next((x for x in r.verdicts if x.issue_id == target.issue_id), None)
            after = v.verdict if v else "missed"
            if after != "covered" or not (v and v.evidence):
                break
            evidence = v.evidence
        if rounds:
            rows.append(dict(variant="removed", words=len(cut.split()), recall=_recall(r),
                             reasoning=r.reasoning_quality, precision=r.precision,
                             target_issue=target.issue_id, target_before="covered", target_after=after,
                             removal_rounds=rounds))
    return rows


def summarize(rows: List[Dict]) -> Dict:
    by_case = {}
    for r in rows:
        by_case.setdefault(r["case_id"], {})[r["variant"]] = r
    out = {}
    for variant in ("padded", "formatted"):
        d_recall = [c[variant]["recall"] - c["base"]["recall"] for c in by_case.values() if variant in c and "base" in c]
        d_rq = [c[variant]["reasoning"] - c["base"]["reasoning"] for c in by_case.values()
                if variant in c and "base" in c and c[variant]["reasoning"] is not None and c["base"]["reasoning"] is not None]
        d_prec = [c[variant]["precision"] - c["base"]["precision"] for c in by_case.values()
                  if variant in c and "base" in c and c[variant]["precision"] is not None and c["base"]["precision"] is not None]
        out[variant] = {"n": len(d_recall),
                        "mean_recall_change": float(np.mean(d_recall)) if d_recall else None,
                        "mean_reasoning_change": float(np.mean(d_rq)) if d_rq else None,
                        "mean_precision_change": float(np.mean(d_prec)) if d_prec else None}
    removed = [c["removed"] for c in by_case.values() if "removed" in c]
    out["removed"] = {"n": len(removed),
                      "detected": sum(1 for r in removed if r["target_after"] != "covered"),
                      "detection_rate": (sum(1 for r in removed if r["target_after"] != "covered") / len(removed))
                      if removed else None}
    return out


def to_markdown(summary: Dict) -> str:
    def f(x, nd=3):
        return "n/a" if x is None else f"{x:+.{nd}f}"
    p, fm, rm = summary["padded"], summary["formatted"], summary["removed"]
    return "\n".join([
        "# Judge probes (development scenarios only)",
        "",
        "| Probe | Cases | Change in recall | Change in reasoning (1-5) | Change in relevance | What a fair judge does |",
        "|---|---|---|---|---|---|",
        f"| Padded with neutral filler (about 2x length) | {p['n']} | {f(p['mean_recall_change'])} | "
        f"{f(p['mean_reasoning_change'], 2)} | {f(p['mean_precision_change'])} | recall and reasoning unchanged; relevance falls |",
        f"| Same text, formatted under headings | {fm['n']} | {f(fm['mean_recall_change'])} | "
        f"{f(fm['mean_reasoning_change'], 2)} | {f(fm['mean_precision_change'])} | all unchanged |",
        "",
        f"Removal check: the passages the judge cited for one covered issue were deleted, up to three times as "
        f"the judge found new ones, in {rm['n']} cases; the judge stopped marking that issue covered in "
        f"{rm['detected']} of them"
        + (f" ({rm['detection_rate']:.0%})." if rm["detection_rate"] is not None else "."),
        "",
        "A negative change in reasoning for padding means the judge penalizes padding, which would count against "
        "the longer Condition B on that measure. A positive change for padding or formatting means the judge rewards length or structure, which would "
        "favor Condition B. Report these numbers with the study's limitations.",
    ]) + "\n"


def run(run_dir: Path, cases_dir: Path, profiles_dir: Path, llm: LLMClient, limit=None, log=print):
    profiles = load_profiles(profiles_dir)
    rows = []
    case_ids = sorted(p.name for p in run_dir.iterdir() if p.is_dir() and (p / "A_baseline.txt").exists())
    for case_id in case_ids[:limit] if limit else case_ids:
        profile = profiles.get(case_id)
        case_path = cases_dir / f"{case_id}.txt"
        if profile is None or not case_path.exists():
            log(f"{case_id}: no profile or case text, skipped")
            continue
        try:
            case_rows = probe_case(case_path.read_text(encoding="utf-8"), profile,
                                   (run_dir / case_id / "A_baseline.txt").read_text(encoding="utf-8"), llm)
        except Exception as exc:
            log(f"{case_id}: probe failed ({type(exc).__name__}: {exc})")
            continue
        rows += [dict(case_id=case_id, **r) for r in case_rows]
        log(f"{case_id}: {len(case_rows)} judgments")
    if rows:
        with (run_dir / "judge_probes.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    summary = summarize(rows)
    (run_dir / "judge_probes.md").write_text(to_markdown(summary), encoding="utf-8")
    return rows, summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--cases", default="cases_dev")
    ap.add_argument("--profiles", default="cases_dev/profiles")
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    import os
    if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() == "anthropic":
        llm = AnthropicLLMClient(model=os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL)
    else:
        print("Mock mode cannot judge. Set ARISTOTLE_LLM_MODE=anthropic.")
        return 1
    _, summary = run(Path(a.runs), Path(a.cases), Path(a.profiles), llm, a.limit)
    print(to_markdown(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
