#!/usr/bin/env python3
"""Final validation against ground truth coded by human subject-matter experts.

The main study scored every output against Expert Judgment Profiles that a
model drafted from the teaching notes (the synthetic validation). This
module repeats the comparison for a subset of cases against issue lists
coded by people with business expertise, who read the case and its
teaching note and filled in study/sme_coding/Aristotle_Expert_Coding_Workbook.xlsx.
The coders never see an AI output. The study's existing outputs are reused:
nothing is re-run.

    python -m study.sme_validation import study/sme_coding/returned/*.xlsx
    python -m study.sme_validation import-review study/sme_coding/reviewed/*.xlsx
    python -m study.sme_validation import --quick study/sme_coding/quick/*.xlsx
    python -m study.sme_validation setup
    ARISTOTLE_LLM_MODE=anthropic python -m study.sme_validation score
    python -m study.sme_validation analyze

import   turns each returned coding workbook (issues coded from scratch) into
         one profile per case in study/profiles_sme/<coder>/<case>.yaml
import-review  turns each returned review workbook (the study's model-drafted
         profiles kept, edited or removed issue by issue, plus missing issues
         added) into profiles in study/profiles_sme/review_<reviewer>/; these
         are reported separately as human-reviewed, not human-coded
setup    makes runs/sme/<coder>/r1 and r2, which link to the study's own
         output folders (runs/study1 and runs/study1_r2) for the coded cases
score    scores those outputs against each coder's profiles with the study
         judge (judgments are written inside runs/sme, never into the study)
analyze  writes runs/sme/results.md and results.json

The comparison (does an output raise a coded issue?) is still made by the
study's model judge; only the ground truth is human. The report must say so.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ROOT / "study" / "profiles_sme"
RUNS = ROOT / "runs" / "sme"
STUDY_RUNS = [ROOT / "runs" / "study1", ROOT / "runs" / "study1_r2"]
SME_CASES = ["213358", "233629", "253969", "213380", "243794", "264098"]
SCORE = {"covered": 1.0, "partial": 0.5, "missed": 0.0}
DIM_MAP = {
    "evidence": "evidence", "alternatives": "alternatives", "stakeholders": "stakeholders",
    "virtues and character": "virtues_character", "moral obligations": "moral_wisdom_counsel",
    "bias": "bias_audit", "ai and analytics": "ai_analytics_audit",
    "reflection and learning": "reflection_learning",
}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "coder"


# ---------------------------------------------------------------- import

def read_workbook(path: Path):
    """(coder_info, {case_id: {"disposition": str, "issues": [dict]}}, problems)."""
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    info = {}
    if "About you" in wb.sheetnames:
        ws = wb["About you"]
        for row in ws.iter_rows(min_row=1, max_col=2, values_only=True):
            if row[0]:
                info[str(row[0]).strip()] = "" if row[1] is None else str(row[1]).strip()
    cases, problems = {}, []
    for ws in wb.worksheets:
        m = re.match(r"\d+\.\s*Case\s+(\d+)", ws.title)
        if not m:
            continue
        cid = m.group(1)
        disposition = str(ws["A6"].value or "").strip()
        issues = []
        for r in range(10, 10 + 40):
            statement = ws.cell(r, 2).value
            if not statement or not str(statement).strip():
                continue
            dim_label = str(ws.cell(r, 3).value or "").strip().lower()
            sal = str(ws.cell(r, 4).value or "Core").strip().lower()
            stated = str(ws.cell(r, 5).value or "Stated").strip().lower()
            where = str(ws.cell(r, 6).value or "").strip()
            if dim_label not in DIM_MAP:
                problems.append(f"{path.name} case {cid} row {r}: dimension '{ws.cell(r, 3).value}' not recognised, issue skipped")
                continue
            issues.append({"statement": str(statement).strip(), "dimension": DIM_MAP[dim_label],
                           "salience": "supporting" if sal.startswith("sup") else "core",
                           "explicit": not stated.startswith("impl"), "where": where})
        if issues:
            cases[cid] = {"disposition": "" if disposition.lower().startswith("no position") else disposition,
                          "issues": issues}
    return info, cases, problems


def cmd_import(paths, kind="human_coded"):
    from study.profiles import ExpertIssue, ExpertProfile, save_profile
    for p in map(Path, paths):
        info, cases, problems = read_workbook(p)
        name = info.get("Your name") or p.stem
        coder = slug(name)
        out = PROFILES / coder
        out.mkdir(parents=True, exist_ok=True)
        role = "; ".join(v for k, v in info.items() if k != "Your name" and v)
        for cid, c in sorted(cases.items()):
            prof = ExpertProfile(
                case_id=cid, status="verified", drafted_by=f"human expert coder ({coder})",
                verified_by=f"human expert coder ({coder})",
                notes=f"Coded by hand from the case and its teaching note. Coder details: {role}"[:900],
                expert_disposition=c["disposition"], disposition_quote="",
                issues=[ExpertIssue(id=f"{cid}-H{n:02d}", statement=i["statement"], dimension=i["dimension"],
                                    salience=i["salience"], explicit=i["explicit"],
                                    evidence_quote=i["where"] or "(location not given)")
                        for n, i in enumerate(c["issues"], start=1)])
            save_profile(prof, out / f"{cid}.yaml")
        (out / "coder.json").write_text(json.dumps({"source_file": p.name, "kind": kind, **info}, indent=2), encoding="utf-8")
        n = sum(len(c["issues"]) for c in cases.values())
        print(f"{p.name}: coder '{coder}', {len(cases)} cases, {n} issues -> {out}")
        for msg in problems:
            print("  " + msg)
    return 0


def read_review_workbook(path: Path, drafts):
    """{case_id: {"issues": [...], "disposition": str, "counts": {...}}}, problems.

    drafts: {case_id: ExpertProfile} of the model-drafted study profiles the
    review sheet was built from. Rows are matched to draft issues by their text."""
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    out, problems = {}, []
    for ws in wb.worksheets:
        m = re.match(r"\d+\.\s*Case\s+(\d+)", ws.title)
        if not m or m.group(1) not in drafts:
            continue
        cid, draft = m.group(1), drafts[m.group(1)]
        by_text = {i.statement.strip(): i for i in draft.issues}
        issues, counts, seen = [], {"keep": 0, "edit": 0, "remove": 0, "unreviewed": 0, "added": 0}, set()
        missing_header = None
        for r in range(8, ws.max_row + 1):
            b = ws.cell(r, 2).value
            if b and str(b).strip() == "Missing issue":
                missing_header = r
                break
            if not b or str(b).strip() not in by_text:
                continue
            d = by_text[str(b).strip()]
            seen.add(d.id)
            verdict = str(ws.cell(r, 7).value or "").strip().lower()
            if verdict == "remove":
                counts["remove"] += 1
                continue
            if verdict not in ("keep", "edit"):
                counts["unreviewed"] += 1
            dim, sal, text = d.dimension, d.salience, d.statement
            if verdict == "edit":
                counts["edit"] += 1
                text = str(ws.cell(r, 8).value or "").strip() or text
                lab = str(ws.cell(r, 9).value or "").strip().lower()
                if lab:
                    if lab in DIM_MAP:
                        dim = DIM_MAP[lab]
                    else:
                        problems.append(f"{path.name} case {cid} row {r}: dimension '{lab}' not recognised, kept '{dim}'")
                pr = str(ws.cell(r, 10).value or "").strip().lower()
                if pr:
                    sal = "supporting" if pr.startswith("sup") else "core"
            elif verdict == "keep":
                counts["keep"] += 1
            issues.append({"id": d.id, "statement": text, "dimension": dim, "salience": sal,
                           "explicit": d.explicit, "where": d.evidence_quote})
        if len(seen) != len(draft.issues):
            problems.append(f"{path.name} case {cid}: {len(draft.issues) - len(seen)} draft issue(s) not found in the sheet")
        if missing_header:
            n = 0
            for r in range(missing_header + 1, ws.max_row + 1):
                text = ws.cell(r, 2).value
                if not text or not str(text).strip():
                    continue
                lab = str(ws.cell(r, 3).value or "").strip().lower()
                if lab not in DIM_MAP:
                    problems.append(f"{path.name} case {cid} added row {r}: dimension '{ws.cell(r, 3).value}' not recognised, issue skipped")
                    continue
                n += 1
                issues.append({"id": f"{cid}-R{n:02d}", "statement": str(text).strip(), "dimension": DIM_MAP[lab],
                               "salience": "supporting" if str(ws.cell(r, 4).value or "").lower().startswith("sup") else "core",
                               "explicit": not str(ws.cell(r, 5).value or "").lower().startswith("impl"),
                               "where": str(ws.cell(r, 6).value or "").strip()})
            counts["added"] = n
        if counts["keep"] + counts["edit"] + counts["remove"] + counts["added"] == 0:
            continue  # case not reviewed
        agree = str(ws["G5"].value or "").strip().lower()
        disposition = draft.expert_disposition
        if agree == "edit" and str(ws["H5"].value or "").strip():
            disposition = str(ws["H5"].value).strip()
        out[cid] = {"issues": issues, "disposition": disposition, "counts": counts}
    return out, problems


def cmd_import_review(paths):
    from study.profiles import ExpertIssue, ExpertProfile, load_profiles, save_profile
    drafts = load_profiles(ROOT / "study" / "profiles")
    for p in map(Path, paths):
        cases, problems = read_review_workbook(p, drafts)
        reviewer = "review_" + slug(p.stem)
        out = PROFILES / reviewer
        out.mkdir(parents=True, exist_ok=True)
        for cid, c in sorted(cases.items()):
            prof = ExpertProfile(
                case_id=cid, status="verified", drafted_by=drafts[cid].drafted_by or "model",
                verified_by=f"human expert reviewer ({reviewer})",
                notes="Model-drafted study profile reviewed issue by issue by a human expert: " + json.dumps(c["counts"]),
                expert_disposition=c["disposition"], disposition_quote="",
                issues=[ExpertIssue(id=i["id"], statement=i["statement"], dimension=i["dimension"], salience=i["salience"],
                                    explicit=i["explicit"], evidence_quote=i["where"] or "(location not given)")
                        for i in c["issues"]])
            save_profile(prof, out / f"{cid}.yaml")
        totals = {k: sum(c["counts"][k] for c in cases.values()) for k in ("keep", "edit", "remove", "unreviewed", "added")}
        (out / "coder.json").write_text(json.dumps({"source_file": p.name, "kind": "human_reviewed_ai_draft",
                                                     "counts_by_case": {k: v["counts"] for k, v in cases.items()},
                                                     "totals": totals}, indent=2), encoding="utf-8")
        print(f"{p.name}: reviewer '{reviewer}', {len(cases)} cases; kept {totals['keep']}, edited {totals['edit']}, "
              f"removed {totals['remove']}, added {totals['added']}" + (f", {totals['unreviewed']} left blank (kept)" if totals["unreviewed"] else ""))
        for msg in problems:
            print("  " + msg)
    return 0


# ---------------------------------------------------------------- setup / score

def coders():
    return sorted(d.name for d in PROFILES.iterdir() if d.is_dir()) if PROFILES.exists() else []


def cmd_setup():
    if not coders():
        print("No coders imported yet. Run: python -m study.sme_validation import <workbooks>")
        return 1
    for coder in coders():
        cases = sorted(p.stem for p in (PROFILES / coder).glob("*.yaml"))
        for k, src in enumerate(STUDY_RUNS, start=1):
            dst = RUNS / coder / f"r{k}"
            dst.mkdir(parents=True, exist_ok=True)
            for cid in cases:
                link = dst / cid
                if not link.exists():
                    link.symlink_to((src / cid).resolve(), target_is_directory=True)
        print(f"{coder}: {len(cases)} cases linked in {RUNS / coder}")
    return 0


def cmd_score(force=False):
    from advisor.llm_client import AnthropicLLMClient
    from study.common import DEFAULT_STUDY_MODEL
    from study.score_runs import score_runs
    if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() != "anthropic":
        print("Mock mode cannot score. Set ARISTOTLE_LLM_MODE=anthropic.")
        return 1
    llm = AnthropicLLMClient(model=os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL)
    for coder in coders():
        for run in sorted((RUNS / coder).glob("r*")):
            print(f"== {coder} {run.name}")
            score_runs(run, PROFILES / coder, ROOT / "cases_clean", llm, force=force)
    u = llm.usage()
    print(f"[{u['calls']} judge calls, estimated cost "
          f"{'unknown' if u['estimated_cost_usd'] is None else '$%.2f' % u['estimated_cost_usd']}]")
    return 0


# ---------------------------------------------------------------- analyze

def _read(path: Path):
    import csv
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def macro_recall(issue_rows, stated_only=False, cases=None):
    """{(case, condition): recall macro-averaged over dimensions}, pooling runs."""
    acc = defaultdict(lambda: defaultdict(list))
    for r in issue_rows:
        if cases and r["case_id"] not in cases:
            continue
        if stated_only and r["explicit"] not in ("True", True):
            continue
        acc[(r["case_id"], r["condition"])][r["dimension"]].append(SCORE[r["verdict"]])
    return {k: float(np.mean([np.mean(v) for v in dims.values()])) for k, dims in acc.items() if dims}


def per_dimension(issue_rows):
    acc = defaultdict(lambda: defaultdict(list))
    for r in issue_rows:
        acc[r["dimension"]][r["condition"]].append(SCORE[r["verdict"]])
    return {d: {c: (float(np.mean(v)), len(v)) for c, v in sorted(cs.items())} for d, cs in sorted(acc.items())}


def paired(rec, first, second):
    from study.analyze import paired_tests
    pairs = {c: (rec[(c, first)], rec[(c, second)]) for (c, cond) in rec
             if cond == first and (c, second) in rec}
    return paired_tests(pairs)


def coverage_agreement(human_profiles, model_profiles):
    """Agreement, over case x dimension cells, on whether a dimension holds
    at least one issue: humans versus the model-drafted profiles."""
    from knowledge_base.schema import DIMENSION_VOCAB
    a, b = [], []
    for cid, hp in human_profiles.items():
        mp = model_profiles.get(cid)
        if not mp:
            continue
        hd = {i.dimension for i in hp.issues}
        md = {i.dimension for i in mp.issues}
        for d in sorted(DIMENSION_VOCAB):
            a.append(d in hd)
            b.append(d in md)
    if not a:
        return None
    a, b = np.array(a), np.array(b)
    po = float((a == b).mean())
    pe = float(a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean()))
    return {"cells": int(len(a)), "percent_agreement": po,
            "cohens_kappa": (po - pe) / (1 - pe) if pe < 1 else None}


KIND_LABEL = {"human_coded": "Human-coded ground truth (issues coded from scratch by experts)",
              "human_coded_quick": "Quick human-coded ground truth (each expert's five to seven most important issues, from the case alone)",
              "human_reviewed_ai_draft": "Human-reviewed ground truth (model-drafted profiles kept, edited or removed by experts)"}


def _kind(coder: str) -> str:
    f = PROFILES / coder / "coder.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8")).get("kind", "human_coded")
    return "human_reviewed_ai_draft" if coder.startswith("review_") else "human_coded"


def analyze_group(group, model_profiles):
    """Results for one kind of ground truth: per-coder and pooled over coders."""
    from study.profiles import load_profiles
    res = {"coders": {}}
    pooled, pooled_stated, all_rows = defaultdict(list), defaultdict(list), []
    for coder in group:
        runs = sorted((RUNS / coder).glob("r*"))
        rows = [r for run in runs if (run / "issue_scores.csv").exists() for r in _read(run / "issue_scores.csv")]
        if not rows:
            print(f"{coder}: not scored yet")
            continue
        all_rows += rows
        rec, rec_s = macro_recall(rows), macro_recall(rows, stated_only=True)
        for k, v in rec.items():
            pooled[k].append(v)
        for k, v in rec_s.items():
            pooled_stated[k].append(v)
        hp = load_profiles(PROFILES / coder)
        info = json.loads((PROFILES / coder / "coder.json").read_text()) if (PROFILES / coder / "coder.json").exists() else {}
        res["coders"][coder] = {
            "cases": sorted(hp), "n_issues": sum(len(p.issues) for p in hp.values()),
            "review_totals": info.get("totals"),
            "B_minus_A": paired(rec, "A", "B"), "C_minus_A": paired(rec, "A", "C"),
            "coverage_agreement_with_model_profiles": coverage_agreement(hp, model_profiles)}
    if not pooled:
        return None
    mean = {k: float(np.mean(v)) for k, v in pooled.items()}
    mean_s = {k: float(np.mean(v)) for k, v in pooled_stated.items()}
    cases = sorted({c for c, _ in mean})
    res["cases"] = cases
    res["recall_by_condition"] = {cond: float(np.mean([v for (c, k), v in mean.items() if k == cond]))
                                  for cond in ("A", "B", "C") if any(k == cond for _, k in mean)}
    res["B_minus_A"], res["C_minus_A"], res["B_minus_C"] = paired(mean, "A", "B"), paired(mean, "A", "C"), paired(mean, "C", "B")
    res["stated_only_B_minus_A"] = paired(mean_s, "A", "B")
    res["per_case"] = {c: {cond: mean.get((c, cond)) for cond in ("A", "B", "C")} for c in cases}
    res["per_dimension"] = per_dimension(all_rows)
    return res


def cmd_analyze():
    from study.profiles import load_profiles
    model_profiles = load_profiles(ROOT / "study" / "profiles")
    groups = defaultdict(list)
    for coder in coders():
        groups[_kind(coder)].append(coder)
    results = {"note": "Only the ground truth is human; outputs are matched to issues by the study's model judge.",
               "groups": {}}
    cases = set()
    for kind, group in groups.items():
        r = analyze_group(group, model_profiles)
        if r:
            results["groups"][kind] = r
            cases |= set(r["cases"])
    if not results["groups"]:
        print("Nothing scored yet.")
        return 1
    cases = sorted(cases)
    syn_rows = [r for run in STUDY_RUNS if (run / "issue_scores.csv").exists()
                for r in _read(run / "issue_scores.csv") if r["case_id"] in cases and r["profile_status"] == "verified"]
    syn = macro_recall(syn_rows, stated_only=True)
    results["synthetic_same_cases"] = {
        "cases": cases,
        "recall_by_condition": {cond: float(np.mean([v for (c, k), v in syn.items() if k == cond]))
                                for cond in ("A", "B", "C") if any(k == cond for _, k in syn)},
        "B_minus_A": paired(syn, "A", "B"), "C_minus_A": paired(syn, "A", "C")}
    RUNS.mkdir(parents=True, exist_ok=True)
    (RUNS / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (RUNS / "results.md").write_text(to_markdown(results), encoding="utf-8")
    print(to_markdown(results))
    return 0


def _f(x, nd=3):
    return "n/a" if x is None else f"{x:.{nd}f}"


def _cmp_rows(t, label):
    ci = t.get("bootstrap_95ci")
    return (f"| {label} | {_f(t.get('mean_diff_B_minus_A'))} | {t.get('B_better')} / {t.get('A_better')} / {t.get('ties')} | "
            f"{_f(t.get('wilcoxon_p'))} | {'n/a' if not ci else f'{ci[0]:.3f} to {ci[1]:.3f}'} |")


def to_markdown(res):
    s = res["synthetic_same_cases"]
    L = ["# Final validation against human ground truth", "", res["note"], ""]
    for kind, h in res["groups"].items():
        L += [f"## {KIND_LABEL.get(kind, kind)}", "", f"Cases: {', '.join(h['cases'])}. Coders or reviewers: {len(h['coders'])}.", "",
              "| Condition | Recall, this ground truth | Recall, model-drafted profiles (same cases) |", "|---|---|---|"]
        for cond, label in (("A", "Plain AI (A)"), ("B", "Aristotle Advisor (B)"), ("C", "Checklist prompt (C)")):
            L.append(f"| {label} | {_f(h['recall_by_condition'].get(cond))} | {_f(s['recall_by_condition'].get(cond))} |")
        L += ["", "| Comparison | Mean difference | Cases better / worse / tied | Wilcoxon p | 95% bootstrap CI |", "|---|---|---|---|---|"]
        for key, label in (("B_minus_A", "B minus A"), ("C_minus_A", "C minus A"), ("B_minus_C", "B minus C"),
                           ("stated_only_B_minus_A", "B minus A, stated issues only")):
            L.append(_cmp_rows(h[key], label))
        L += ["", "| Case | A | B | C |", "|---|---|---|---|"]
        for c, v in h["per_case"].items():
            L.append(f"| {c} | {_f(v['A'])} | {_f(v['B'])} | {_f(v['C'])} |")
        L += ["", "| Dimension | A | B | C |", "|---|---|---|---|"]
        for d, cs in h["per_dimension"].items():
            L.append(f"| {d} | " + " | ".join(f"{_f(cs[c][0], 2)} ({cs[c][1]})" if c in cs else "n/a" for c in "ABC") + " |")
        L += [""]
        for coder, c in h["coders"].items():
            ca = c["coverage_agreement_with_model_profiles"] or {}
            extra = ""
            if c.get("review_totals"):
                t = c["review_totals"]
                extra = f" Review: kept {t['keep']}, edited {t['edit']}, removed {t['remove']}, added {t['added']}."
            L.append(f"- {coder}: {len(c['cases'])} cases, {c['n_issues']} issues; dimension coverage agreement with the "
                     f"model-drafted profiles {_f(ca.get('percent_agreement'), 2)} (kappa {_f(ca.get('cohens_kappa'), 2)}).{extra}")
        L += [""]
    L += ["With six cases these results are descriptive; a p-value above 0.05 does not show that the systems are equal."]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("import")
    imp.add_argument("workbooks", nargs="+")
    imp.add_argument("--quick", action="store_true", help="one-case quick checks: the expert's own top issues from the case alone")
    rev = sub.add_parser("import-review")
    rev.add_argument("workbooks", nargs="+")
    sub.add_parser("setup")
    sc = sub.add_parser("score")
    sc.add_argument("--force", action="store_true")
    sub.add_parser("analyze")
    a = ap.parse_args()
    if a.cmd == "import":
        return cmd_import(a.workbooks, "human_coded_quick" if a.quick else "human_coded")
    if a.cmd == "import-review":
        return cmd_import_review(a.workbooks)
    if a.cmd == "setup":
        return cmd_setup()
    if a.cmd == "score":
        return cmd_score(a.force)
    return cmd_analyze()


if __name__ == "__main__":
    sys.exit(main())
