#!/usr/bin/env python3
"""List candidate failures for the failure-mode analysis.

    python -m study.failures --runs runs/study1

The spec asks for at least 20 documented substantive failures. This finds
candidates automatically and writes failure_candidates.csv; the researcher
reads each one, decides whether it is a real failure, and writes it up
(what happened, why, which part of the system is responsible, and what
would fix it). Candidates are not failures until someone has checked them.

Sources of candidates:
- core expert issue the Aristotle advisor (B) missed
- issue the plain AI (A) covered but B did not
- factual claims the judge found unsupported by the case
- quotations not found in the knowledge base or the case (if
  source_fidelity.py has been run)
- sources the fidelity judge found distorted or merely decorative, and
  quotations handled incorrectly
- output cut off at the length limit
- judge evidence that could not be found in the output (judge reliability)
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

FIELDS = ["kind", "case_id", "condition", "issue_id", "detail", "is_real_failure", "write_up"]


def find_candidates(run_dir):
    run_dir = Path(run_dir)
    rows = []
    with (run_dir / "issue_scores.csv").open(encoding="utf-8") as fh:
        issues = list(csv.DictReader(fh))
    by = defaultdict(dict)
    for r in issues:
        by[(r["case_id"], r["issue_id"])][r["condition"]] = r
    for (case_id, issue_id), d in sorted(by.items()):
        b, a = d.get("B"), d.get("A")
        if b and b["verdict"] == "missed" and b["salience"] == "core":
            rows.append(dict(kind="core issue missed by B", case_id=case_id, condition="B", issue_id=issue_id,
                             detail=f"dimension {b['dimension']}"))
        if a and b and a["verdict"] == "covered" and b["verdict"] != "covered":
            rows.append(dict(kind="A covered, B did not", case_id=case_id, condition="B", issue_id=issue_id,
                             detail=f"dimension {b['dimension']}; B {b['verdict']}"))
        for cond, r in d.items():
            if r["evidence_found"] == "False" and r["raw_verdict"] != "missed":
                rows.append(dict(kind="judge evidence not in output", case_id=case_id, condition=cond,
                                 issue_id=issue_id, detail=f"judge said {r['raw_verdict']}"))
    for path in sorted((run_dir / "judgments").glob("*.json")):
        case_id, _, cond = path.stem.rpartition("_")
        if cond not in ("A", "B"):
            continue  # fidelity and agreement files
        for claim in json.loads(path.read_text(encoding="utf-8")).get("unsupported_claims", []):
            rows.append(dict(kind="unsupported factual claim", case_id=case_id, condition=cond, issue_id="",
                             detail=claim[:300]))
    citations = run_dir / "citation_fidelity.csv"
    if citations.exists():
        with citations.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["use"] in ("distorted", "decorative"):
                    rows.append(dict(kind=f"{r['use']} use of a source", case_id=r["case_id"], condition="B",
                                     issue_id="", detail=f"{r['dimension']}: {r['entry_id']}. {r['reason']}"[:300]))
                if r["quote_handling"] == "problem":
                    rows.append(dict(kind="quotation handled incorrectly", case_id=r["case_id"], condition="B",
                                     issue_id="", detail=f"{r['dimension']}: {r['entry_id']}. {r['reason']}"[:300]))
    fidelity = run_dir / "source_fidelity.csv"
    if fidelity.exists():
        with fidelity.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["match"] == "unmatched":
                    rows.append(dict(kind="quotation not found in any source", case_id=r["case_id"],
                                     condition=r["condition"], issue_id="", detail=r["quotation"][:300]))
    manifest = run_dir / "manifest.csv"
    if manifest.exists():
        with manifest.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("truncated_calls") not in (None, "", "0"):
                    rows.append(dict(kind="output cut off at length limit", case_id=r["case_id"],
                                     condition=r["condition"], issue_id="", detail=f"{r['truncated_calls']} calls"))
                if r.get("status") == "error":
                    rows.append(dict(kind="run error", case_id=r["case_id"], condition=r["condition"],
                                     issue_id="", detail=r.get("error", "")))
    for r in rows:
        r.setdefault("is_real_failure", "")
        r.setdefault("write_up", "")
    with (run_dir / "failure_candidates.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", required=True)
    args = parser.parse_args()
    rows = find_candidates(args.runs)
    counts = defaultdict(int)
    for r in rows:
        counts[r["kind"]] += 1
    for kind, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"{n:4d}  {kind}")
    print(f"{len(rows)} candidates written to failure_candidates.csv. Mark each is_real_failure yes/no.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
