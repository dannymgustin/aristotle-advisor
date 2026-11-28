#!/usr/bin/env python3
"""EXPLORATORY: run the Aristotle Brief (version 2) on the study cases and compare it with
the pre-registered results, using the same judge.

    export ARISTOTLE_LLM_MODE=anthropic
    python tools/eval_brief.py                       # 24 cases, about $6, about 30 minutes

The Brief was designed after the study's results were seen, so this is NOT a confirmatory
test: it shows whether the redesign is promising, to be confirmed on new cases. Run it once,
after tuning on the development scenarios only; do not tune on these results.

Writes runs/brief1/: each brief (<case>/D_brief.json and .txt), the judge's verdicts
(judgments/), manifest.csv (cost and time), and exploratory_results.md, which compares the
Brief (D) with Conditions A, B and C from runs/study1 on the same measures, plus the
withheld-fact test on the 6 cases in cases_withheld/ if present.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import statistics as st
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from advisor.brief import Brief, build_brief_advisor  # noqa: E402
from advisor.llm_client import AnthropicLLMClient, get_llm_client  # noqa: E402
from study.common import DEFAULT_STUDY_MODEL, extract_json  # noqa: E402
from study.judge import judge_agreement, judge_output  # noqa: E402
from study.profiles import load_profiles  # noqa: E402

SCORE = {"covered": 1.0, "partial": 0.5, "missed": 0.0}


def judging_text(brief: Brief) -> str:
    """The brief as the judge sees it: content only, without source ids or the header lines."""
    text = brief.to_text()
    text = "\n".join(l for l in text.splitlines()
                     if not l.startswith(("ARISTOTLE BRIEF", "Generated ")))
    return re.sub(r"\s*\[[a-z][a-z0-9]*(?:-[a-z0-9]+){2,}\]", "", text).strip()


def macro_recall(verdicts, meta, case_id, explicit_only=True):
    by_dim = defaultdict(list)
    for v in verdicts:
        m = meta.get((case_id, v["issue_id"]))
        if not m or (explicit_only and m["explicit"] not in ("True", "true", "1")):
            continue
        by_dim[m["dimension"]].append(SCORE[v["verdict"]])
    return st.mean(st.mean(x) for x in by_dim.values()) if by_dim else None


def all_recall(verdicts):
    return st.mean(SCORE[v["verdict"]] for v in verdicts) if verdicts else None


def paired(a: dict, b: dict):
    cases = sorted(set(a) & set(b))
    d = [b[c] - a[c] for c in cases]
    if not d:
        return None
    try:
        from scipy.stats import wilcoxon
        p = float(wilcoxon(d).pvalue) if any(d) else 1.0
    except Exception:
        p = None
    rng = random.Random(0)
    boots = sorted(st.mean(rng.choice(d) for _ in d) for _ in range(5000))
    return {"n": len(d), "mean_diff": st.mean(d), "higher": sum(x > 0 for x in d), "lower": sum(x < 0 for x in d),
            "p": p, "ci": (boots[124], boots[4874])}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", default="cases_clean")
    ap.add_argument("--compare", default="runs/study1")
    ap.add_argument("--out", default="runs/brief1")
    ap.add_argument("--profiles", default="study/profiles")
    ap.add_argument("--withheld", default="cases_withheld")
    ap.add_argument("--withheld-results", default="runs/withheld1/robustness_withheld.csv")
    args = ap.parse_args()
    if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() != "anthropic":
        print("Set ARISTOTLE_LLM_MODE=anthropic (this calls the live model and the judge).")
        return 1
    out, compare = Path(args.out), Path(args.compare)
    (out / "judgments").mkdir(parents=True, exist_ok=True)
    profiles = load_profiles(args.profiles)
    advisor_llm = get_llm_client()
    judge_llm = AnthropicLLMClient(model=os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL)
    advisor = build_brief_advisor(advisor_llm)

    manifest_path = out / "manifest.csv"
    manifest = {r["case_id"]: r for r in csv.DictReader(manifest_path.open())} if manifest_path.exists() else {}
    cases = sorted(Path(args.cases).glob("*.txt"))
    for n, path in enumerate(cases, 1):
        cid = path.stem
        if cid not in profiles:
            continue
        cdir = out / cid
        bjson = cdir / "D_brief.json"
        if not bjson.exists():
            cdir.mkdir(parents=True, exist_ok=True)
            advisor_llm.reset_usage()
            t0 = time.time()
            brief = advisor.build(path.read_text(encoding="utf-8"))
            u = advisor_llm.usage()
            bjson.write_text(json.dumps(brief.to_dict(), indent=2), encoding="utf-8")
            (cdir / "D_brief.txt").write_text(brief.to_text(), encoding="utf-8")
            manifest[cid] = {"case_id": cid, "calls": u["calls"], "cost_usd": f"{u['estimated_cost_usd'] or 0:.4f}",
                             "seconds": f"{time.time() - t0:.0f}", "truncated_calls": u["truncated_calls"],
                             "problems": "; ".join(brief.problems)}
            with manifest_path.open("w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(next(iter(manifest.values())).keys()))
                w.writeheader()
                w.writerows(manifest.values())
            print(f"[{n}/{len(cases)}] {cid}: brief done ({manifest[cid]['seconds']}s, ${float(manifest[cid]['cost_usd']):.3f})")
        brief = Brief(**json.loads(bjson.read_text(encoding="utf-8")))
        jpath = out / "judgments" / f"{cid}_D.json"
        if not jpath.exists():
            res = judge_output(path.read_text(encoding="utf-8"), profiles[cid], judging_text(brief), judge_llm)
            agree = judge_agreement(brief.final_lean, profiles[cid].expert_disposition, judge_llm)
            jpath.write_text(json.dumps({"verdicts": [v.__dict__ for v in res.verdicts], "precision": res.precision,
                                         "reasoning_quality": res.reasoning_quality,
                                         "uncertainty_handling": res.uncertainty_handling,
                                         "unsupported_claims": res.unsupported_claims, "problems": res.problems,
                                         "agreement": agree}, indent=2), encoding="utf-8")
            print(f"[{n}/{len(cases)}] {cid}: judged")

    # ------------------------------------------------------------------ compare
    meta = {(r["case_id"], r["issue_id"]): r for r in csv.DictReader((compare / "issue_scores.csv").open())}
    outputs = {(r["case_id"], r["condition"]): r for r in csv.DictReader((compare / "output_scores.csv").open())}
    rec, rec_all, prec, rq, unc, unsup, words, agree = (defaultdict(dict) for _ in range(8))
    for f in sorted((compare / "judgments").glob("*_[ABC].json")):
        cid, cond = f.stem.rsplit("_", 1)
        d = json.loads(f.read_text())
        r = macro_recall(d["verdicts"], meta, cid)
        if r is not None:
            rec[cond][cid] = r
            rec_all[cond][cid] = all_recall(d["verdicts"])
    for (cid, cond), o in outputs.items():
        for store, key in ((prec, "precision"), (rq, "reasoning_quality"), (unc, "uncertainty_handling"),
                           (unsup, "unsupported_claims")):
            try:
                store[cond][cid] = float(o[key])
            except (KeyError, ValueError, TypeError):
                pass
        if o.get("decision_agreement"):
            agree[cond][cid] = o["decision_agreement"]
        try:
            from study.score_runs import output_text
            t = output_text(compare, cid, cond)
            if t:
                words[cond][cid] = len(t.split())
        except Exception:
            pass
    for f in sorted((out / "judgments").glob("*_D.json")):
        cid = f.stem[:-2]
        d = json.loads(f.read_text())
        rec["D"][cid] = macro_recall(d["verdicts"], meta, cid)
        rec_all["D"][cid] = all_recall(d["verdicts"])
        for store, val in ((prec, d.get("precision")), (rq, d.get("reasoning_quality")),
                           (unc, d.get("uncertainty_handling")), (unsup, len(d.get("unsupported_claims") or []))):
            if val is not None:
                store["D"][cid] = float(val)
        words["D"][cid] = len(judging_text(Brief(**json.loads((out / cid / "D_brief.json").read_text()))).split())
        agree["D"][cid] = (d.get("agreement") or {}).get("agreement", "")

    def mean(dct):
        vals = [v for v in dct.values() if v is not None]
        return st.mean(vals) if vals else float("nan")

    conds = [c for c in "ABCD" if rec.get(c)]
    L = ["# EXPLORATORY: the Aristotle Brief (version 2) against the pre-registered conditions", "",
         "The Brief was designed after the study's results were seen. These figures show whether the redesign "
         "is promising; they are not a confirmatory test and must be confirmed on new cases. Same 24 cases, same "
         f"judge ({judge_llm.model_name}), same scoring as `{compare}` (Condition B and A averaged over two runs there; "
         "here every condition is compared on run 1).", "",
         "| Measure | " + " | ".join({"A": "A plain AI", "B": "B full advisor", "C": "C checklist", "D": "D Brief"}[c] for c in conds) + " |",
         "|---|" + "---|" * len(conds)]
    rows = [("Expert-issue recall, explicit (macro)", rec, "{:.3f}"), ("Recall, all issues", rec_all, "{:.3f}"),
            ("Relevance of points (precision)", prec, "{:.3f}"), ("Reasoning quality (1 to 5)", rq, "{:.2f}"),
            ("Uncertainty handling (0 to 1)", unc, "{:.2f}"), ("Unsupported claims per output", unsup, "{:.2f}"),
            ("Words judged", words, "{:.0f}")]
    for c in list(unc):                      # the judge rates 1 to 5; the study reports it rescaled to 0 to 1
        unc[c] = {k: (v - 1) / 4 for k, v in unc[c].items()}
    for label, store, fmt in rows:
        L.append(f"| {label} | " + " | ".join(fmt.format(mean(store.get(c, {}))) for c in conds) + " |")
    L.append("| Agrees with the teaching note (agrees / partly) | " + " | ".join(
        f"{sum(v == 'agrees' for v in agree[c].values())} / {sum(v == 'partly' for v in agree[c].values())}" for c in conds) + " |")
    if manifest:
        cost = [float(r["cost_usd"]) for r in manifest.values()]
        secs = [float(r["seconds"]) for r in manifest.values()]
        L += ["", f"Brief cost per case: mean ${st.mean(cost):.3f}; time per case: mean {st.mean(secs):.0f} s "
                  f"(2 model calls; the full advisor makes 13)."]
    L += ["", "## Paired differences in explicit-dimension recall (D minus each condition)", "",
          "| Comparison | Cases | Mean difference | D higher | D lower | Wilcoxon p | Bootstrap 95% CI |", "|---|---|---|---|---|---|---|"]
    for c in "ABC":
        if rec.get(c):
            r = paired(rec[c], rec["D"])
            if r:
                p = "n/a" if r["p"] is None else f"{r['p']:.3f}"
                L.append(f"| D minus {c} | {r['n']} | {r['mean_diff']:+.3f} | {r['higher']} | {r['lower']} | {p} | "
                         f"{r['ci'][0]:+.3f} to {r['ci'][1]:+.3f} |")

    # ----------------------------------------------------------- withheld fact
    wdir = Path(args.withheld)
    if wdir.exists():
        from study.robustness import SYSTEM as R_SYSTEM, WITHHELD_TEMPLATE
        wrows = []
        for path in sorted(wdir.glob("*__withheld.txt")):
            cache = out / "withheld" / f"{path.stem}.json"
            if not cache.exists():
                cache.parent.mkdir(parents=True, exist_ok=True)
                brief = advisor.build(path.read_text(encoding="utf-8"))
                change_file = wdir / f"{path.stem}.change.md"
                change = change_file.read_text(encoding="utf-8") if change_file.exists() else "(not recorded)"
                data = extract_json(judge_llm.complete(R_SYSTEM, WITHHELD_TEMPLATE.format(change=change, variant=judging_text(brief))))
                cache.write_text(json.dumps({"brief": brief.to_dict(), "verdict": str(data.get("verdict")),
                                             "reason": str(data.get("reason", ""))}, indent=2), encoding="utf-8")
                print(f"withheld {path.stem}: {data.get('verdict')}")
            d = json.loads(cache.read_text())
            wrows.append((path.stem.split("__")[0], d["verdict"], d["reason"]))
        prior = defaultdict(lambda: defaultdict(int))
        if Path(args.withheld_results).exists():
            for r in csv.DictReader(open(args.withheld_results)):
                prior[r["condition"]][r["verdict"]] += 1
        for _, v, _ in wrows:
            prior["D"][v] += 1
        L += ["", f"## Uncertainty: one fact withheld ({len(wrows)} cases)", "",
              "| Condition | Noticed the gap | Ignored it | Assumed or invented it |", "|---|---|---|---|"]
        for c in [c for c in "ABD" if prior.get(c)]:
            L.append(f"| {c} | {prior[c]['notices_gap']} | {prior[c]['ignores']} | {prior[c]['assumes_or_invents']} |")
        L += [""] + [f"- {cid} (D): {v}. {reason}" for cid, v, reason in wrows]

    u = judge_llm.usage()
    L += ["", f"Judge calls this session: {u['calls']}, estimated ${u['estimated_cost_usd'] or 0:.2f}."]
    (out / "exploratory_results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
