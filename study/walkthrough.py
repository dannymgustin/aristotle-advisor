#!/usr/bin/env python3
"""Write a case walkthrough (Markdown) for the final report.

    python -m study.walkthrough --runs runs/study1 --case 264105

For one case it puts side by side: the expert issues, how each system was
scored on them with the judge's evidence quotations, the two systems'
recommendations, and space for the researcher's own commentary. The spec
asks for at least ten detailed walkthroughs; the commentary section is what
makes one "detailed", and only the researcher can write it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from study.profiles import load_profiles

ROOT = Path(__file__).resolve().parent.parent
LABEL = {"covered": "Covered", "partial": "Partial", "missed": "Missed"}


def _excerpt(text: str, limit: int = 1500) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " [...]"


def build_walkthrough(run_dir, case_id, profiles_dir, cases_dir) -> str:
    run_dir = Path(run_dir)
    profile = load_profiles(profiles_dir)[case_id.split("__")[0]]
    judged = {}
    for cond in ("A", "B"):
        path = run_dir / "judgments" / f"{case_id}_{cond}.json"
        if path.exists():
            judged[cond] = json.loads(path.read_text(encoding="utf-8"))
    verdict = {c: {v["issue_id"]: v for v in d["verdicts"]} for c, d in judged.items()}

    case_text = (Path(cases_dir) / f"{case_id}.txt").read_text(encoding="utf-8")
    memo = json.loads((run_dir / case_id / "B_aristotle.json").read_text(encoding="utf-8"))
    lean = next(s["body"] for s in memo["sections"] if s["title"].startswith("Advisory Lean"))
    dissent = next(s["body"] for s in memo["sections"] if s["title"].startswith("Strongest Dissenting"))
    baseline = (run_dir / case_id / "A_baseline.txt").read_text(encoding="utf-8")

    lines = [f"# Case walkthrough: {case_id}", "",
             f"Profile status: {profile.status}.", "",
             "## The case in brief", "", "[Researcher: two or three sentences on the situation and the decision.]",
             "", "<details><summary>Case text</summary>", "", case_text.strip(), "", "</details>", "",
             "## Expert issues and how each system did", "",
             "| Issue | Dimension | Plain AI (A) | Aristotle (B) |", "|---|---|---|---|"]
    for i in profile.issues:
        a = verdict.get("A", {}).get(i.id, {}).get("verdict", "not scored")
        b = verdict.get("B", {}).get(i.id, {}).get("verdict", "not scored")
        lines.append(f"| {i.statement} | {i.dimension} | {LABEL.get(a, a)} | {LABEL.get(b, b)} |")
    for cond, name in (("A", "Plain AI"), ("B", "Aristotle advisor")):
        d = judged.get(cond)
        if not d:
            continue
        covered = sum(1 for v in d["verdicts"] if v["verdict"] == "covered")
        partial = sum(1 for v in d["verdicts"] if v["verdict"] == "partial")
        lines += ["", f"**{name}:** {covered} covered, {partial} partial, of {len(d['verdicts'])}. "
                  f"Reasoning quality {d.get('reasoning_quality')}. "
                  f"Unsupported claims: {len(d.get('unsupported_claims', []))}."]
        quotes = [f"- {v['issue_id']} ({v['verdict']}): \"{v['evidence']}\"" for v in d["verdicts"] if v["evidence"]]
        if quotes:
            lines += ["", "Judge's evidence:", ""] + quotes
    lines += ["", "## What each system recommended", "", "### Plain AI (A)", "", _excerpt(baseline), "",
              "### Aristotle advisor (B): advisory lean", "", _excerpt(lean), "",
              "### Aristotle advisor (B): strongest dissenting case", "", _excerpt(dissent), "",
              "## Researcher's commentary", "",
              "[Where did the eight dimensions or the gateway change the advice? What did each system miss "
              "that the teaching note raises? Do you agree with the judge's scores? Any failure worth logging?]", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", required=True)
    parser.add_argument("--case", required=True, action="append")
    parser.add_argument("--profiles", default=str(ROOT / "study" / "profiles"))
    parser.add_argument("--cases", default=str(ROOT / "cases_clean"))
    args = parser.parse_args()
    out = Path(args.runs) / "walkthroughs"
    out.mkdir(exist_ok=True)
    for case_id in args.case:
        (out / f"{case_id}.md").write_text(
            build_walkthrough(args.runs, case_id, args.profiles, args.cases), encoding="utf-8")
        print(f"wrote {out / (case_id + '.md')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
