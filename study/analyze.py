#!/usr/bin/env python3
"""Compare Condition A (plain AI advisor) with Condition B (the Aristotle
advisor) on the scored runs, and write results.md and results.json.

    python -m study.analyze --runs runs/study1

Primary result (spec 6.3, 9.1): Expert-Issue Recall on explicit issues,
macro-averaged over each case's explicit dimensions (covered = 1,
partial = 0.5, missed = 0), compared case by case between conditions.
Also reported: the PJAS composite (spec 9.5), relevance, reasoning,
uncertainty handling, source fidelity, decision agreement, all-issue and
core-issue recall, and the system-functionality targets (spec 14.2). Uses only cases whose profile is verified,
unless --include-drafts is given (then the report says so in its title).

Tests: Wilcoxon signed-rank and paired t-test on per-case recall, a
bootstrap 95% interval for the mean difference, and an exact McNemar test
on issue-level coverage (covered vs. not). Per-dimension figures are
descriptive only: with this few cases per dimension they are not tests.

If runs/<study>/human_check/ratings.csv has been filled in, it also reports
agreement between the human ratings and the judge (Cohen's kappa).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy import stats

from knowledge_base.schema import DIMENSION_VOCAB

SCORE = {"covered": 1.0, "partial": 0.5, "missed": 0.0}


def _read(path: Path):
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def paired_case_recall(issue_rows, salience=None):
    """{case_id: (recall_A, recall_B)} for cases scored under both conditions."""
    acc = defaultdict(lambda: defaultdict(list))
    for r in issue_rows:
        if salience and r["salience"] != salience:
            continue
        acc[r["case_id"]][r["condition"]].append(SCORE[r["verdict"]])
    return {c: (float(np.mean(d["A"])), float(np.mean(d["B"])))
            for c, d in acc.items() if d.get("A") and d.get("B")}


def bootstrap_ci(diffs, n_boot=10000, seed=2026):
    rng = np.random.default_rng(seed)
    diffs = np.asarray(diffs, dtype=float)
    means = rng.choice(diffs, size=(n_boot, len(diffs)), replace=True).mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def paired_tests(pairs):
    a = np.array([p[0] for p in pairs.values()])
    b = np.array([p[1] for p in pairs.values()])
    d = b - a
    out = {"n_cases": int(len(d)), "mean_A": float(a.mean()) if len(a) else None,
           "mean_B": float(b.mean()) if len(b) else None,
           "mean_diff_B_minus_A": float(d.mean()) if len(d) else None,
           "B_better": int((d > 0).sum()), "A_better": int((d < 0).sum()), "ties": int((d == 0).sum())}
    if len(d) >= 2 and np.any(d != 0):
        out["wilcoxon_p"] = float(stats.wilcoxon(b, a, zero_method="wilcox").pvalue)
        sd = d.std(ddof=1)
        out["paired_t_p"] = float(stats.ttest_rel(b, a).pvalue) if sd > 0 else None
        out["cohens_dz"] = float(d.mean() / sd) if sd > 0 else None
        out["bootstrap_95ci"] = bootstrap_ci(d)
    return out


def mcnemar_issue_level(issue_rows):
    """Exact McNemar on issues scored under both conditions (covered or not)."""
    by = defaultdict(dict)
    for r in issue_rows:
        by[(r["case_id"], r["issue_id"])][r["condition"]] = r["verdict"] == "covered"
    only_b = sum(1 for v in by.values() if v.get("B") and v.get("A") is False)
    only_a = sum(1 for v in by.values() if v.get("A") and v.get("B") is False)
    n = only_a + only_b
    p = float(stats.binomtest(only_b, n, 0.5).pvalue) if n else None
    return {"covered_by_B_only": only_b, "covered_by_A_only": only_a, "exact_p": p}


def per_dimension(issue_rows):
    acc = defaultdict(lambda: defaultdict(list))
    for r in issue_rows:
        acc[r["dimension"]][r["condition"]].append(SCORE[r["verdict"]])
    out = {}
    for dim in sorted(DIMENSION_VOCAB):
        d = acc.get(dim, {})
        cases = {r["case_id"] for r in issue_rows if r["dimension"] == dim}
        out[dim] = {"n_issues": len(d.get("A", [])), "n_cases": len(cases),
                    "recall_A": float(np.mean(d["A"])) if d.get("A") else None,
                    "recall_B": float(np.mean(d["B"])) if d.get("B") else None}
    return out


def _float(v):
    return None if v in (None, "", "None") else float(v)


def case_components(issue_rows, output_rows):
    """Per case and condition: the PJAS components (spec 9.5).

    recall_explicit_macro: Expert-Issue Recall on explicit issues, computed
        per dimension and then averaged over the case's explicit
        dimensions, so a dimension with many issues does not dominate.
    precision: share of the points the output raised that were relevant.
    reasoning: judge's reasoning-quality rating rescaled from 1-5 to 0-1.
    fidelity: share of the advisor's citations judged faithful (B only).
    pjas_core = mean(recall_explicit_macro, precision, reasoning), the same
        formula for both conditions; pjas_full adds fidelity for B.
    Equal weights; the report must state them.
    """
    by_dim = defaultdict(lambda: defaultdict(list))
    for r in issue_rows:
        if r["explicit"] in ("True", True):
            by_dim[(r["case_id"], r["condition"])][r["dimension"]].append(SCORE[r["verdict"]])
    comps = {}
    for r in output_rows:
        key = (r["case_id"], r["condition"])
        dims = by_dim.get(key, {})
        recall = float(np.mean([np.mean(v) for v in dims.values()])) if dims else None
        rq = _float(r.get("reasoning_quality"))
        c = {"recall_explicit_macro": recall, "precision": _float(r.get("precision")),
             "reasoning": (rq - 1) / 4 if rq is not None else None,
             "uncertainty": ((_float(r.get("uncertainty_handling")) - 1) / 4
                             if _float(r.get("uncertainty_handling")) is not None else None),
             "fidelity": _float(r.get("source_fidelity")), "agreement": r.get("decision_agreement", "")}
        core = [c[k] for k in ("recall_explicit_macro", "precision", "reasoning") if c[k] is not None]
        c["pjas_core"] = float(np.mean(core)) if core else None
        full = core + ([c["fidelity"]] if c["fidelity"] is not None else [])
        c["pjas_full"] = float(np.mean(full)) if full else None
        comps[key] = c
    return comps


def paired_from_components(comps, field):
    pairs = {}
    for (case, cond), c in comps.items():
        other = comps.get((case, "B" if cond == "A" else "A"))
        if cond == "A" and other and c[field] is not None and other[field] is not None:
            pairs[case] = (c[field], other[field])
    return pairs


def paired_between(comps, field, first, second):
    """{case: (first_value, second_value)} for any two conditions."""
    pairs = {}
    for (case, cond), c in comps.items():
        other = comps.get((case, second))
        if cond == first and other and c[field] is not None and other[field] is not None:
            pairs[case] = (c[field], other[field])
    return pairs


def holm(pvalues):
    """Holm-Bonferroni adjusted p-values, same order as given (None kept)."""
    idx = [i for i, p in enumerate(pvalues) if p is not None]
    order = sorted(idx, key=lambda i: pvalues[i])
    adjusted = [None] * len(pvalues)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(order) - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def ablation(comps):
    """Secondary, pre-specified comparisons when Condition C was run:
    B vs C (what architecture and grounding add beyond the checklist) and
    C vs A (what the checklist adds to plain advice), on the primary
    measure and on PJAS, with Holm correction across the four tests."""
    if not any(cond == "C" for (_, cond) in comps):
        return None
    out = {}
    for label, (x, y) in (("B_vs_C", ("C", "B")), ("C_vs_A", ("A", "C"))):
        for field in ("recall_explicit_macro", "pjas_core"):
            res = paired_tests(paired_between(comps, field, x, y))
            res["compared"] = f"{y} minus {x}"
            out[f"{label}:{field}"] = res
    keys = list(out)
    adj = holm([out[k].get("wilcoxon_p") for k in keys])
    for k, a in zip(keys, adj):
        out[k]["wilcoxon_p_holm"] = a
    return out


def secondary_family(comps):
    """The pre-registered secondary family (docs/PREREGISTRATION.md, H2 to H4):
    H2 PJAS B vs A; H3 recall B vs C; H4 recall C vs A. Holm correction
    across whichever of these can be computed (H3 and H4 need Condition C)."""
    fam = {"H2_pjas_B_minus_A": paired_tests(paired_from_components(comps, "pjas_core"))}
    if any(cond == "C" for (_, cond) in comps):
        fam["H3_recall_B_minus_C"] = paired_tests(paired_between(comps, "recall_explicit_macro", "C", "B"))
        fam["H4_recall_C_minus_A"] = paired_tests(paired_between(comps, "recall_explicit_macro", "A", "C"))
    keys = list(fam)
    for k, a in zip(keys, holm([fam[k].get("wilcoxon_p") for k in keys])):
        fam[k]["wilcoxon_p_holm"] = a
    return fam


def length_check(run_dir: Path, comps):
    """Output length by condition, and whether B's advantage in recall
    tracks how much longer its output is. A strong positive correlation
    would suggest length, not judgment, explains part of the difference."""
    from study.score_runs import output_text
    words = {}
    for (case, cond) in comps:
        try:
            text = output_text(run_dir, case, cond)
        except Exception:
            text = None
        if text:
            words[(case, cond)] = len(text.split())
    by_cond = defaultdict(list)
    for (case, cond), w in words.items():
        by_cond[cond].append(w)
    out = {"mean_words": {k: float(np.mean(v)) for k, v in by_cond.items()}}
    ratios, diffs = [], []
    for (case, cond), c in comps.items():
        if cond != "A":
            continue
        b = comps.get((case, "B"))
        if b and (case, "A") in words and (case, "B") in words and c["recall_explicit_macro"] is not None \
                and b["recall_explicit_macro"] is not None:
            ratios.append(words[(case, "B")] / max(1, words[(case, "A")]))
            diffs.append(b["recall_explicit_macro"] - c["recall_explicit_macro"])
    out["n_pairs"] = len(ratios)
    if len(ratios) >= 5 and len(set(ratios)) > 1 and len(set(diffs)) > 1:
        rho, p = stats.spearmanr(ratios, diffs)
        out["spearman_length_ratio_vs_recall_gain"] = float(rho)
        out["spearman_p"] = float(p)
    return out


def gateway_behavior(run_dir: Path, comps):
    """From the advisor's saved JSON: how often the dissenting case changed
    the lean, and stated confidence against decision agreement (a simple
    calibration table; descriptive only)."""
    changed = defaultdict(int)
    table = defaultdict(lambda: defaultdict(int))
    for (case, cond), c in comps.items():
        if cond != "B":
            continue
        path = run_dir / case / "B_aristotle.json"
        if not path.exists():
            continue
        memo = json.loads(path.read_text(encoding="utf-8"))
        meta = ((memo.get("gateway") or {}).get("gate4_third_kind_judgment") or {}).get("metadata", {})
        changed[meta.get("dissent_effect_level") or meta.get("dissent_changed_lean", "not stated")] += 1
        table[meta.get("confidence", "not stated")][c.get("agreement") or "not scored"] += 1
    if not changed:
        return None
    return {"dissent_changed_lean": dict(changed),
            "confidence_by_agreement": {k: dict(v) for k, v in table.items()}}


def _overlap(run_dir: Path):
    from study.redundancy import analyze_runs
    try:
        return analyze_runs(run_dir)
    except Exception:
        return None


def human_agreement(ratings_path: Path, key_path: Path):
    """Cohen's kappa between the human's verdicts and the judge's."""
    if not ratings_path.exists() or not key_path.exists():
        return None
    from sklearn.metrics import cohen_kappa_score
    key = {r["item_code"]: r for r in _read(key_path)}
    human, judge = [], []
    for r in _read(ratings_path):
        hv = (r.get("human_verdict") or "").strip().lower()
        if hv in SCORE and r["item_code"] in key:
            human.append(hv)
            judge.append(key[r["item_code"]]["judge_verdict"])
    if len(human) < 5:
        return {"n_rated": len(human), "note": "too few ratings to compute agreement"}
    labels = ["missed", "partial", "covered"]
    return {"n_rated": len(human),
            "percent_agreement": float(np.mean([h == j for h, j in zip(human, judge)])),
            "cohens_kappa": float(cohen_kappa_score(human, judge, labels=labels)),
            "weighted_kappa_linear": float(cohen_kappa_score(human, judge, labels=labels, weights="linear"))}


def _fmt(x, nd=3):
    return "n/a" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


_NUMERIC_OUTPUT_FIELDS = ("recall", "precision", "reasoning_quality", "uncertainty_handling",
                          "unsupported_claims", "source_fidelity")


def load_rows(run_dirs):
    """Issue and output rows from one or more scored runs of the same cases.

    With several runs (repeated runs of each case, to reduce run-to-run
    noise), issue rows are pooled, so a case's recall becomes the mean over
    runs, and numeric output fields are averaged per case and condition.
    """
    run_dirs = [Path(r) for r in run_dirs]
    issue_rows = [r for d in run_dirs for r in _read(d / "issue_scores.csv")]
    if len(run_dirs) == 1:
        return issue_rows, _read(run_dirs[0] / "output_scores.csv")
    grouped = defaultdict(list)
    for d in run_dirs:
        for r in _read(d / "output_scores.csv"):
            grouped[(r["case_id"], r["condition"])].append(r)
    output_rows = []
    for rows in grouped.values():
        merged = dict(rows[0])
        for f in _NUMERIC_OUTPUT_FIELDS:
            vals = [_float(r.get(f)) for r in rows]
            vals = [v for v in vals if v is not None]
            merged[f] = str(float(np.mean(vals))) if vals else ""
        merged["n_runs"] = str(len(rows))
        output_rows.append(merged)
    return issue_rows, output_rows


def analyze(run_dir: Path, include_drafts=False, extra_runs=()):
    issue_rows, output_rows = load_rows([run_dir, *extra_runs])
    statuses = {r["case_id"]: r["profile_status"] for r in issue_rows}
    if not include_drafts:
        issue_rows = [r for r in issue_rows if r["profile_status"] == "verified"]
        output_rows = [r for r in output_rows if r["profile_status"] == "verified"]
    comps = case_components(issue_rows, output_rows)
    pairs = paired_case_recall(issue_rows)
    rq = defaultdict(list)
    unsupported = defaultdict(list)
    for r in output_rows:
        if r["case_id"] in pairs:
            if r["reasoning_quality"] not in ("", "None"):
                rq[r["condition"]].append(float(r["reasoning_quality"]))
            unsupported[r["condition"]].append(float(r["unsupported_claims"]))
    by_cond = defaultdict(lambda: defaultdict(list))
    agreement = defaultdict(lambda: defaultdict(int))
    for (case, cond), c in comps.items():
        for k in ("precision", "uncertainty", "fidelity", "pjas_full"):
            if c[k] is not None:
                by_cond[cond][k].append(c[k])
        agreement[cond][c["agreement"] or "not scored"] += 1
    from study.functionality import measure
    results = {
        "profiles": "verified and draft" if include_drafts else "verified only",
        "cases_excluded_as_draft": sorted(c for c, s in statuses.items() if s != "verified") if not include_drafts else [],
        "primary_explicit_recall_macro": paired_tests(paired_from_components(comps, "recall_explicit_macro")),
        "pjas_core": paired_tests(paired_from_components(comps, "pjas_core")),
        "precision_mean": {k: float(np.mean(v["precision"])) for k, v in by_cond.items() if v["precision"]},
        "uncertainty_mean": {k: float(np.mean(v["uncertainty"])) for k, v in by_cond.items() if v["uncertainty"]},
        "source_fidelity_mean_B": float(np.mean(by_cond["B"]["fidelity"])) if by_cond["B"]["fidelity"] else None,
        "pjas_full_mean_B": float(np.mean(by_cond["B"]["pjas_full"])) if by_cond["B"]["pjas_full"] else None,
        "decision_agreement": {k: dict(v) for k, v in agreement.items()},
        "functionality": measure(run_dir),
        "all_issues": paired_tests(pairs),
        "core_issues": paired_tests(paired_case_recall(issue_rows, salience="core")),
        "issue_level_mcnemar": mcnemar_issue_level(issue_rows),
        "per_dimension": per_dimension(issue_rows),
        "reasoning_quality_mean": {k: float(np.mean(v)) for k, v in rq.items()},
        "unsupported_claims_mean": {k: float(np.mean(v)) for k, v in unsupported.items()},
        "per_case": {c: {"A": a, "B": b} for c, (a, b) in sorted(pairs.items())},
        "human_judge_agreement": human_agreement(run_dir / "human_check" / "ratings.csv",
                                                 run_dir / "human_check" / "key.csv"),
        "secondary_family": secondary_family(comps),
        "ablation": ablation(comps),
        "length": length_check(run_dir, comps),
        "gateway_behavior": gateway_behavior(run_dir, comps),
        "dimension_overlap": _overlap(run_dir),
    }
    return results


def to_markdown(res) -> str:
    m = res["all_issues"]
    lines = [f"# Results: Condition A (plain AI) vs Condition B (Aristotle advisor)",
             "", f"Profiles used: {res['profiles']}."]
    if res["cases_excluded_as_draft"]:
        lines.append(f"Excluded (profile still a draft): {', '.join(res['cases_excluded_as_draft'])}.")
    lines += ["", "## Primary result and composite score", "",
              "| | Expert-Issue Recall, explicit dimensions (macro) | PJAS (recall, relevance, reasoning) |",
              "|---|---|---|"]
    p, q = res["primary_explicit_recall_macro"], res["pjas_core"]
    for label, key in (("Cases", "n_cases"), ("Mean, A", "mean_A"), ("Mean, B", "mean_B"),
                       ("Mean difference, B minus A", "mean_diff_B_minus_A"), ("Cases where B higher", "B_better"),
                       ("Cases where A higher", "A_better"), ("Wilcoxon signed-rank p", "wilcoxon_p"),
                       ("Paired t-test p", "paired_t_p"), ("Effect size (Cohen's dz)", "cohens_dz")):
        lines.append(f"| {label} | {_fmt(p.get(key))} | {_fmt(q.get(key))} |")
    pci, qci = p.get("bootstrap_95ci"), q.get("bootstrap_95ci")
    lines.append(f"| Bootstrap 95% CI of difference | {_fmt(pci[0]) + ' to ' + _fmt(pci[1]) if pci else 'n/a'} | "
                 f"{_fmt(qci[0]) + ' to ' + _fmt(qci[1]) if qci else 'n/a'} |")
    lines += ["", "PJAS is the equal-weight mean of explicit-dimension recall (macro-averaged over dimensions), "
              "relevance of the points raised, and reasoning quality rescaled to 0-1, computed the same way for "
              "both conditions. With source fidelity added, the Aristotle advisor's mean is "
              f"{_fmt(res['pjas_full_mean_B'])}.",
              "", "## Secondary measures", "",
              f"Relevance of points raised (precision), mean: A {_fmt(res['precision_mean'].get('A'))}, "
              f"B {_fmt(res['precision_mean'].get('B'))}.",
              f"Uncertainty handling (0-1), mean: A {_fmt(res['uncertainty_mean'].get('A'))}, "
              f"B {_fmt(res['uncertainty_mean'].get('B'))}.",
              f"Source fidelity of the advisor's citations (share judged faithful): {_fmt(res['source_fidelity_mean_B'])}.",
              f"Decision agreement with the teaching note (secondary, descriptive): "
              f"A {res['decision_agreement'].get('A', {})}; B {res['decision_agreement'].get('B', {})}.",
              "", "## All expert issues (covered = 1, partial = 0.5)", "",
              "| | All issues | Core issues |", "|---|---|---|"]
    c = res["core_issues"]
    for label, key in (("Cases", "n_cases"), ("Mean recall, A", "mean_A"), ("Mean recall, B", "mean_B"),
                       ("Mean difference, B minus A", "mean_diff_B_minus_A"), ("Cases where B higher", "B_better"),
                       ("Cases where A higher", "A_better"), ("Ties", "ties"),
                       ("Wilcoxon signed-rank p", "wilcoxon_p"), ("Paired t-test p", "paired_t_p"),
                       ("Effect size (Cohen's dz)", "cohens_dz")):
        lines.append(f"| {label} | {_fmt(m.get(key))} | {_fmt(c.get(key))} |")
    ci, cci = m.get("bootstrap_95ci"), c.get("bootstrap_95ci")
    lines.append(f"| Bootstrap 95% CI of difference | {_fmt(ci[0]) + ' to ' + _fmt(ci[1]) if ci else 'n/a'} | "
                 f"{_fmt(cci[0]) + ' to ' + _fmt(cci[1]) if cci else 'n/a'} |")
    mc = res["issue_level_mcnemar"]
    lines += ["", f"Issue level: covered by B only {mc['covered_by_B_only']}, by A only "
              f"{mc['covered_by_A_only']}, exact McNemar p = {_fmt(mc['exact_p'])}.",
              "", "## By dimension (descriptive only)", "",
              "| Dimension | Cases | Issues | Recall A | Recall B |", "|---|---|---|---|---|"]
    for dim, d in res["per_dimension"].items():
        lines.append(f"| {dim} | {d['n_cases']} | {d['n_issues']} | {_fmt(d['recall_A'])} | {_fmt(d['recall_B'])} |")
    lines += ["", "## Other measures", "",
              f"Judge's reasoning-quality rating (1 to 5), mean: A {_fmt(res['reasoning_quality_mean'].get('A'), 2)}, "
              f"B {_fmt(res['reasoning_quality_mean'].get('B'), 2)}.",
              f"Unsupported factual claims per output, mean: A {_fmt(res['unsupported_claims_mean'].get('A'), 2)}, "
              f"B {_fmt(res['unsupported_claims_mean'].get('B'), 2)}."]
    f = res["functionality"]
    lines += ["", "## System functionality against the specification's targets", "",
              "| Measure | Result | Target |", "|---|---|---|"]
    for name, label, target in (("successful_processing", "Successful processing", ">= 90%"),
                                 ("eight_dimension_completion", "Eight-dimension completion", ">= 95%"),
                                 ("traceable_source_support", "Dimension analyses citing a source", ">= 95%"),
                                 ("fabricated_quotation_candidates", "Unmatched quotations (check by hand)", "0"),
                                 ("authority_separation", "Human/AI authority separation", "100%")):
        v = f.get(name)
        shown = "n/a" if v is None else (str(v) if isinstance(v, int) else f"{v:.1%}")
        lines.append(f"| {label} | {shown} | {target} |")
    h = res["human_judge_agreement"]
    lines += ["", "## Agreement between the human check and the judge", ""]
    if not h:
        lines.append("No human ratings yet.")
    elif "cohens_kappa" not in h:
        lines.append(f"{h['n_rated']} items rated; {h['note']}.")
    else:
        lines.append(f"{h['n_rated']} items: agreement {_fmt(h['percent_agreement'], 2)}, Cohen's kappa "
                     f"{_fmt(h['cohens_kappa'], 2)}, linear-weighted kappa {_fmt(h['weighted_kappa_linear'], 2)}.")
    fam = res.get("secondary_family") or {}
    if fam:
        lines += ["", "## Pre-registered secondary hypotheses (Holm-corrected)", "",
                  "| Hypothesis | Cases | Mean difference | Wilcoxon p | Holm-adjusted p | Bootstrap 95% CI |",
                  "|---|---|---|---|---|---|"]
        for key, r in fam.items():
            ci = r.get("bootstrap_95ci")
            lines.append(f"| {key} | {r['n_cases']} | {_fmt(r.get('mean_diff_B_minus_A'))} | {_fmt(r.get('wilcoxon_p'))} | "
                         f"{_fmt(r.get('wilcoxon_p_holm'))} | {_fmt(ci[0]) + ' to ' + _fmt(ci[1]) if ci else 'n/a'} |")
    ab = res.get("ablation")
    if ab:
        lines += ["", "## Ablation detail (exploratory): the checklist in one prompt (Condition C)", "",
                  "| Comparison | Measure | Cases | Mean difference | Wilcoxon p | Holm-adjusted p |",
                  "|---|---|---|---|---|---|"]
        for key, r in ab.items():
            label, field = key.split(":")
            lines.append(f"| {r['compared']} | {field} | {r['n_cases']} | {_fmt(r.get('mean_diff_B_minus_A'))} | "
                         f"{_fmt(r.get('wilcoxon_p'))} | {_fmt(r.get('wilcoxon_p_holm'))} |")
        lines.append("")
        lines.append("B minus C estimates what the separate dimensions, the knowledge base and the gateway add "
                     "beyond asking for the same sections in one prompt.")
    ln = res.get("length") or {}
    if ln.get("mean_words"):
        lines += ["", "## Output length", "",
                  "Mean words judged: " + ", ".join(f"{k} {v:.0f}" for k, v in sorted(ln["mean_words"].items())) + "."]
        if "spearman_length_ratio_vs_recall_gain" in ln:
            lines.append(f"Across {ln['n_pairs']} cases, Spearman correlation between B/A length ratio and B's "
                         f"recall gain: {_fmt(ln['spearman_length_ratio_vs_recall_gain'], 2)} "
                         f"(p = {_fmt(ln['spearman_p'])}). A strong positive value means length may explain part of the gain.")
    gb = res.get("gateway_behavior")
    if gb:
        lines += ["", "## What the dissenting case changed", "",
                  f"Advisory lean changed by the dissenting case: {gb['dissent_changed_lean']}.",
                  f"Stated confidence by decision agreement: {gb['confidence_by_agreement']}."]
    ov = res.get("dimension_overlap")
    if ov:
        top = ov["most_similar"][0]
        lines += ["", "## Overlap between dimension analyses (exploratory)", "",
                  f"Mean similarity between pairs of dimension analyses: {ov['mean_pairwise_similarity']:.2f}. "
                  f"Most similar pair: {top['pair'][0]} / {top['pair'][1]} ({top['similarity']:.2f}). "
                  "See `python -m study.redundancy` for detail."]
    lines += ["", "## Limitations to state in the report", "",
              "- One researcher; no independent human raters. The judge is a language model, checked against "
              "the researcher's own ratings on a sample, and the researcher is not blind to which system is which.",
              "- The advisor, the profile drafter and the judge are all Claude models.",
              "- Expert profiles were drafted by a model from the teaching notes, reviewed and corrected in a separate model session, and spot-checked by the researcher on a random sample of 6 profiles; they were not all verified by a person.",
              "- The two systems' outputs differ in length and format, which the judge can see.",
              "- Per-dimension figures rest on few cases and are not significance tests."]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", required=True, help="scored run folder (results are written here)")
    parser.add_argument("--repeat-runs", nargs="*", default=[],
                        help="further scored runs of the same cases, averaged with --runs")
    parser.add_argument("--include-drafts", action="store_true")
    args = parser.parse_args()
    run_dir = Path(args.runs)
    res = analyze(run_dir, include_drafts=args.include_drafts, extra_runs=[Path(p) for p in args.repeat_runs])
    if args.repeat_runs:
        res["runs_averaged"] = [str(run_dir)] + list(args.repeat_runs)
    (run_dir / "results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    md = to_markdown(res)
    (run_dir / "results.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
