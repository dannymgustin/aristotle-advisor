#!/usr/bin/env python3
"""Final validation against the case authors' own answers (human-expert ground truth).

Each AABRI teaching note contains discussion questions and the case author's
own suggested answers. Here every answered question becomes one ground-truth
unit: the question and the author's answer, copied verbatim from the teaching
note. Nothing is summarized, reworded or selected by a model; the only step is
cutting the answer section at the line where each answer begins (SPEC below),
which the researcher checks against the teaching notes.

The study's existing outputs (Conditions A and B, two runs; Condition C, one
run) are then scored against these units by the study's judge, with the same
blinding and evidence rules as the main study. Only the ground truth is human;
the matching of outputs to units is made by a model.

    python -m study.tn_validation split      # writes study/tn_units/ and the check sheet
    ARISTOTLE_LLM_MODE=anthropic python -m study.tn_validation score
    python -m study.tn_validation analyze    # writes runs/tn/results.md

Rules for the cut, applied to every note:
- Units are the author's answers to the discussion questions, in the order
  they appear. A unit runs from the line where the answer begins (usually the
  repeated question) to the line before the next answer begins.
- The last unit ends where the answer section ends: references, appendices,
  epilogue, teaching-method or learning-outcome sections, extra questions
  given without answers, or the case text that follows the note.
- Text before the first answer (abstracts, learning objectives, teaching
  approach) is not part of any unit.
- Running page headers of the journal and non-printing characters (such as
  bullet glyphs from the PDF) are removed; nothing else is changed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
NOTES = ROOT / "cases_clean" / "teaching_notes"
UNITS = ROOT / "study" / "tn_units"
RUNS = ROOT / "runs" / "tn"
STUDY_RUNS = {"r1": ROOT / "runs" / "study1", "r2": ROOT / "runs" / "study1_r2"}
SCORE = {"covered": 1.0, "partial": 0.5, "missed": 0.0}

# case id: (1-based line numbers where each answer begins, first line after the answer section)
SPEC = {
    "193100": ([54, 84, 96, 115, 192, 251, 265], 379),
    "193167": ([20, 33, 66, 73], 99),
    "203269": ([111, 130, 158, 171, 182, 199, 209, 216, 229], 239),
    "203297": ([46, 66, 81, 92, 104, 123, 135], 158),
    "213358": ([11, 36, 153, 217], 240),
    "213376": ([18, 237, 305], 460),
    "213380": ([12, 63, 83, 138], 196),
    "213389": ([12, 29, 44, 54], 67),
    "213409": ([50, 61, 72, 97, 134, 178, 195, 203, 414], 421),
    "213495": ([11, 48, 63, 110], 138),
    "223564": ([96, 100, 108, 115, 124, 135, 140, 146], 153),
    "233629": ([89, 106, 111, 128, 136, 152, 183, 209, 234, 248], 258),
    "233676": ([94, 103, 135, 162, 179], 191),
    "233750": ([57, 76, 99, 107, 115, 147], 150),
    "243794": ([3, 6, 20, 27], 74),
    "243831": ([71, 83, 93, 102, 117], 138),
    "253968": ([98, 104, 114, 121, 129], 153),
    "253969": ([59, 111, 153], 238),
    "254025": ([72, 389, 413, 458], 478),
    "254064": ([18, 46, 78, 112], 150),
    "264085": ([29, 41, 57, 71, 96, 110], 135),
    "264098": ([82, 93, 104, 125, 146], 160),
    "264105": ([95, 104, 113, 121, 127, 135], 142),
    "264131": ([40, 76, 108, 148], 220),
}
HEADER = re.compile(r"^\s*(Journal of Business Cases and Applications\s+Volume\s+\d+|.{3,80},\s*[Pp]age\s+\d+)\s*$")


@dataclass
class Unit:
    id: str
    first_line: int
    last_line: int
    words: int
    text: str


def cut(case_id: str):
    lines = (NOTES / f"{case_id}.txt").read_text(encoding="utf-8").split("\n")
    starts, end = SPEC[case_id]
    bounds = list(starts) + [end]
    units = []
    for k in range(len(starts)):
        a, b = bounds[k], bounds[k + 1]
        body = [l for l in lines[a - 1:b - 1] if not HEADER.match(l)]
        text = " ".join(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\uf0b7\uf0a7]", " ", " ".join(body)).split())
        units.append(Unit(f"{case_id}-T{k + 1:02d}", a, b - 1, len(text.split()), text))
    return units, len(lines)


def cmd_split():
    import yaml
    UNITS.mkdir(parents=True, exist_ok=True)
    rows = []
    for cid in sorted(SPEC):
        units, n_lines = cut(cid)
        digest = hashlib.sha256((NOTES / f"{cid}.txt").read_bytes()).hexdigest()
        (UNITS / f"{cid}.yaml").write_text(yaml.safe_dump({
            "case_id": cid, "source": f"cases_clean/teaching_notes/{cid}.txt", "source_sha256": digest,
            "checked_by_researcher": False, "units": [asdict(u) for u in units]},
            sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
        for u in units:
            w = u.text.split()
            rows.append([cid, u.id, f"{u.first_line}-{u.last_line}", u.words, " ".join(w[:25]), " ".join(w[-15:])])
        print(f"{cid}: {len(units)} units, {sum(u.words for u in units)} words (note has {n_lines} lines)")
    with (UNITS / "CHECK_SHEET.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["case", "unit", "lines", "words", "starts with", "ends with"])
        w.writerows(rows)
    print(f"{len(rows)} units in {len(SPEC)} cases. Check sheet: {UNITS / 'CHECK_SHEET.csv'}")
    return 0


class _Issue:
    def __init__(self, id, statement):
        self.id, self.statement = id, statement


class _Profile:
    def __init__(self, issues):
        self.issues = issues


def load_units(case_id):
    import yaml
    d = yaml.safe_load((UNITS / f"{case_id}.yaml").read_text(encoding="utf-8"))
    return _Profile([_Issue(u["id"], "Question from the teaching note and the case author's own answer: " + u["text"])
                     for u in d["units"]]), d


def cmd_score(force=False):
    from advisor.llm_client import AnthropicLLMClient
    from study.common import DEFAULT_STUDY_MODEL
    from study.judge import judge_output
    from study.score_runs import output_text
    if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() != "anthropic":
        print("Mock mode cannot score. Set ARISTOTLE_LLM_MODE=anthropic.")
        return 1
    llm = AnthropicLLMClient(model=os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL)
    rows = []
    for cid in sorted(SPEC):
        profile, meta = load_units(cid)
        if hashlib.sha256((NOTES / f"{cid}.txt").read_bytes()).hexdigest() != meta["source_sha256"]:
            print(f"{cid}: teaching note changed since the split; run split again")
            return 1
        case_text = (ROOT / "cases_clean" / f"{cid}.txt").read_text(encoding="utf-8")
        for run, run_dir in STUDY_RUNS.items():
            for cond in ("A", "B", "C"):
                text = output_text(run_dir, cid, cond)
                if text is None:
                    continue
                cache = RUNS / "judgments" / run / f"{cid}_{cond}.json"
                cache.parent.mkdir(parents=True, exist_ok=True)
                if cache.exists() and not force:
                    d = json.loads(cache.read_text(encoding="utf-8"))
                else:
                    try:
                        res = judge_output(case_text, profile, text, llm)
                    except Exception as exc:
                        print(f"{cid} {run} {cond}: judge FAILED ({type(exc).__name__}: {exc})")
                        continue
                    d = dict(asdict(res), judge_model=llm.model_name)
                    cache.write_text(json.dumps(d, indent=2), encoding="utf-8")
                for v in d["verdicts"]:
                    rows.append(dict(case_id=cid, run=run, condition=cond, unit_id=v["issue_id"], verdict=v["verdict"],
                                     raw_verdict=v["raw_verdict"], evidence_found=v["evidence_found"]))
                rec = np.mean([SCORE[v["verdict"]] for v in d["verdicts"]])
                print(f"{cid} {run} {cond}: recall {rec:.2f}")
    with (RUNS / "unit_scores.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["case_id", "run", "condition", "unit_id", "verdict", "raw_verdict", "evidence_found"])
        w.writeheader()
        w.writerows(rows)
    u = llm.usage()
    print(f"[{u['calls']} judge calls, estimated cost "
          f"{'unknown' if u['estimated_cost_usd'] is None else '$%.2f' % u['estimated_cost_usd']}]")
    return 0


def case_recall(rows, exclude=()):
    """{(case, condition): mean unit score}, pooling the runs."""
    acc = defaultdict(list)
    for r in rows:
        if r["case_id"] not in exclude:
            acc[(r["case_id"], r["condition"])].append(SCORE[r["verdict"]])
    return {k: float(np.mean(v)) for k, v in acc.items()}


def paired(rec, first, second):
    from study.analyze import paired_tests
    return paired_tests({c: (rec[(c, first)], rec[(c, second)]) for (c, k) in rec if k == first and (c, second) in rec})


def cmd_analyze():
    with (RUNS / "unit_scores.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out = {"note": "Ground truth: the case authors' own answers to the teaching-note discussion questions, verbatim. "
                   "Outputs matched to answers by the study's model judge."}
    for label, excl in (("all_cases", ()), ("excluding_truncated_A", ("213409", "264085"))):
        rec = case_recall(rows, excl)
        out[label] = {
            "n_cases": len({c for c, _ in rec}),
            "recall": {k: float(np.mean([v for (c, kk), v in rec.items() if kk == k])) for k in "ABC"},
            "B_minus_A": paired(rec, "A", "B"), "C_minus_A": paired(rec, "A", "C"), "B_minus_C": paired(rec, "C", "B")}
    r1 = [r for r in rows if r["run"] == "r1"]
    r2 = [r for r in rows if r["run"] == "r2"]
    out["by_run_B_minus_A"] = {"r1": paired(case_recall(r1), "A", "B"), "r2": paired(case_recall(r2), "A", "B")}
    rec = case_recall(rows)
    out["per_case"] = {c: {k: rec.get((c, k)) for k in "ABC"} for c in sorted({c for c, _ in rec})}
    out["n_units"] = len({r["unit_id"] for r in rows})
    (RUNS / "results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    md = to_markdown(out)
    (RUNS / "results.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


def _f(x, nd=3):
    return "n/a" if x is None else f"{x:.{nd}f}"


def to_markdown(o):
    L = ["# Final validation against the case authors' own answers", "", o["note"], "",
         f"Ground-truth units (answered questions): {o['n_units']}.", ""]
    for label, title in (("all_cases", "All cases"), ("excluding_truncated_A", "Excluding the two cases with truncated A outputs")):
        s = o[label]
        L += [f"## {title} ({s['n_cases']} cases)", "",
              f"Recall: A {_f(s['recall']['A'])}, B {_f(s['recall']['B'])}, C {_f(s['recall']['C'])}.", "",
              "| Comparison | Mean difference | Cases better / worse / tied | Wilcoxon p | 95% bootstrap CI |", "|---|---|---|---|---|"]
        for key, name in (("B_minus_A", "B minus A"), ("C_minus_A", "C minus A"), ("B_minus_C", "B minus C")):
            t = s[key]
            ci = t.get("bootstrap_95ci")
            L.append(f"| {name} | {_f(t.get('mean_diff_B_minus_A'))} | {t.get('B_better')} / {t.get('A_better')} / {t.get('ties')} | "
                     f"{_f(t.get('wilcoxon_p'))} | {'n/a' if not ci else f'{ci[0]:.3f} to {ci[1]:.3f}'} |")
        L.append("")
    b = o["by_run_B_minus_A"]
    L += [f"B minus A by run: first {_f(b['r1'].get('mean_diff_B_minus_A'))}, second {_f(b['r2'].get('mean_diff_B_minus_A'))}.", "",
          "| Case | A | B | C |", "|---|---|---|---|"]
    for c, v in o["per_case"].items():
        L.append(f"| {c} | {_f(v['A'])} | {_f(v['B'])} | {_f(v['C'])} |")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("split")
    sc = sub.add_parser("score")
    sc.add_argument("--force", action="store_true")
    sub.add_parser("analyze")
    a = ap.parse_args()
    return {"split": cmd_split, "analyze": cmd_analyze}.get(a.cmd, lambda: cmd_score(a.force))()


if __name__ == "__main__":
    sys.exit(main())
