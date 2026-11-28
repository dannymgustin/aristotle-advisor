#!/usr/bin/env python3
"""Batch runner for the validation study.

Runs every case in a folder under one or both study conditions and saves
the outputs, the model used, token counts, and estimated cost.

    Condition A: plain AI advisor, one model call (advisor/baseline.py)
    Condition B: the full Aristotle advisor, 12 model calls

Usage:
    python run_batch.py --cases cases --out runs/pilot
    python run_batch.py --cases cases --out runs/pilot --conditions B --limit 3
    ARISTOTLE_LLM_MODE=anthropic python run_batch.py --cases cases --out runs/study1

Each case is one plain-text file in the cases folder; the file name (without
.txt) is the case id. Put ONLY the case narrative in the file. Never include
the teaching note: it is the expert benchmark the outputs are scored
against, and the advisor must not see it.

Safe to rerun: a case and condition that already has an output file is
skipped unless --force is given, so an interrupted run can be resumed
without paying for the same call twice.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import platform
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from advisor.baseline import BASELINE_SYSTEM_PROMPT, BASELINE_USER_TEMPLATE, BaselineAdvisor
from advisor.factory import build_advisor
from advisor.fingerprint import fingerprints
from advisor.structured_baseline import StructuredBaselineAdvisor
from advisor.llm_client import LLMClient, get_llm_client
from knowledge_base.traditions import ALL_TRADITIONS, SECULAR_ONLY

CONDITION_FILES = {"A": "A_baseline.txt", "B": "B_aristotle.txt", "C": "C_structured.txt"}
MANIFEST_FIELDS = [
    "case_id", "condition", "status", "model", "calls", "input_tokens", "output_tokens",
    "truncated_calls", "estimated_cost_usd", "seconds", "error", "served_models",
]


# A case file that still contains teaching-note material would let the advisor
# see the expert answer it is being scored against.
LEAK_RE = re.compile(r"teaching\s+notes?|suggested\s+(?:answers|responses)|teacher'?s\s+notes?",
                     re.IGNORECASE)


def load_cases(cases_dir: Path):
    """Return (case_id, text) pairs for every non-empty .txt file, sorted by id.

    Refuses to continue if any case file appears to contain teaching-note
    material, so a bad split can never reach the advisor.
    """
    cases, leaks = [], []
    for path in sorted(Path(cases_dir).glob("*.txt")):
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            continue
        if LEAK_RE.search(text):
            leaks.append(path.name)
        cases.append((path.stem, text))
    if leaks:
        raise SystemExit(
            "These case files mention a teaching note or suggested answers, so the expert "
            "answer may have leaked into what the advisor sees. Fix them before running: "
            + ", ".join(leaks)
        )
    return cases


def _package_version(name: str) -> str:
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:
        return "not installed"


def run_batch(cases_dir, out_dir, conditions, llm: LLMClient, allowed_traditions=None,
              limit=None, force=False, log=print, allow_changed=False):
    """Run the batch and return the manifest rows written this time."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = load_cases(cases_dir)
    if limit:
        cases = cases[:limit]
    if not cases:
        raise SystemExit(f"No .txt case files found in {cases_dir}")

    advisor = build_advisor(llm, allowed_traditions=allowed_traditions)
    baseline = BaselineAdvisor(llm)
    structured = StructuredBaselineAdvisor(llm)

    run_info = {
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": llm.model_name,
        "conditions": list(conditions),
        "traditions": sorted(allowed_traditions) if allowed_traditions is not None else "all",
        "case_count": len(cases),
        "python": platform.python_version(),
        "anthropic_package": _package_version("anthropic"),
        "packages": {name: _package_version(name) for name in
                     ("pydantic", "PyYAML", "scikit-learn", "numpy", "scipy", "anthropic")},
        "platform": platform.platform(),
        "baseline_prompt_sha256": hashlib.sha256(
            (BASELINE_SYSTEM_PROMPT + BASELINE_USER_TEMPLATE).encode("utf-8")
        ).hexdigest(),
        "sampling": (f"temperature {os.environ['ARISTOTLE_TEMPERATURE']}" if os.environ.get("ARISTOTLE_TEMPERATURE")
                     else "provider default temperature; no seed"),
        "dimension_workers": os.environ.get("ARISTOTLE_WORKERS") or "4",
        "retriever": os.environ.get("ARISTOTLE_RETRIEVER") or "tfidf",
        **fingerprints(),
    }
    info_path = out_dir / "run_info.json"
    if info_path.exists():
        # Resuming: keep the original record and note this session under it.
        previous = json.loads(info_path.read_text(encoding="utf-8"))
        checked = list(fingerprints()) + ["model", "traditions", "retriever"]
        changed = [k for k in checked if k in previous and previous[k] != run_info[k]]
        if changed and not allow_changed:
            raise SystemExit(
                "Refusing to resume: " + ", ".join(changed) + " changed since this run started. "
                "The study protocol freezes the model, the tradition selection, the prompts and the "
                "knowledge base; start a new --out folder, "
                "or pass --allow-changed if this is not a study run."
            )
        previous.setdefault("resumed", []).append(run_info)
        run_info = previous
    info_path.write_text(json.dumps(run_info, indent=2), encoding="utf-8")

    manifest_path = out_dir / "manifest.csv"
    new_file = not manifest_path.exists()
    rows = []
    with manifest_path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS)
        if new_file:
            writer.writeheader()
        for index, (case_id, text) in enumerate(cases, start=1):
            case_dir = out_dir / case_id
            case_dir.mkdir(exist_ok=True)
            for condition in conditions:
                target = case_dir / CONDITION_FILES[condition]
                if target.exists() and not force:
                    log(f"[{index}/{len(cases)}] {case_id} {condition}: already done, skipped")
                    continue
                llm.reset_usage()
                started = time.time()
                row = {"case_id": case_id, "condition": condition, "status": "ok", "error": ""}
                try:
                    if condition == "A":
                        target.write_text(baseline.advise(text), encoding="utf-8")
                    elif condition == "C":
                        target.write_text(structured.advise(text), encoding="utf-8")
                    else:
                        memo = advisor.build(text)
                        if memo.dimension_errors:
                            # Keep the partial memo for inspection, but do not mark the
                            # case done, so a rerun repeats it (PREREGISTRATION.md, Sec. 7).
                            (case_dir / "B_aristotle.partial.json").write_text(
                                json.dumps(memo.to_dict(), indent=2), encoding="utf-8")
                            row["status"] = "partial"
                            row["error"] = "; ".join(f"{k}: {v}" for k, v in memo.dimension_errors.items())[:300]
                        else:
                            (case_dir / "B_aristotle.json").write_text(
                                json.dumps(memo.to_dict(), indent=2), encoding="utf-8"
                            )
                            target.write_text(memo.to_text(), encoding="utf-8")
                except Exception as exc:  # keep going; one bad case must not stop the batch
                    row["status"] = "error"
                    row["error"] = f"{type(exc).__name__}: {exc}"[:300]
                usage = llm.usage()
                row.update(
                    model=usage["model"], calls=usage["calls"], input_tokens=usage["input_tokens"],
                    output_tokens=usage["output_tokens"], truncated_calls=usage["truncated_calls"],
                    estimated_cost_usd=usage["estimated_cost_usd"], seconds=round(time.time() - started, 1),
                    served_models=";".join(usage.get("served_models", [])),
                )
                writer.writerow(row)
                fh.flush()
                rows.append(row)
                log(f"[{index}/{len(cases)}] {case_id} {condition}: {row['status']}"
                    + (f" ({row['error']})" if row["error"] else ""))
    return rows


def summarize(rows) -> str:
    done = [r for r in rows if r["status"] == "ok"]
    failed = [r for r in rows if r["status"] != "ok"]
    costs = [r["estimated_cost_usd"] for r in done]
    total = "unknown" if any(c is None for c in costs) else f"${sum(costs):.2f}"
    truncated = sum(r["truncated_calls"] for r in done)
    lines = [f"{len(done)} run(s) completed, {len(failed)} failed, estimated cost {total}."]
    if truncated:
        lines.append(f"WARNING: {truncated} model call(s) were cut off at the output limit.")
    for r in failed:
        lines.append(f"FAILED: {r['case_id']} {r['condition']}: {r['error']}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cases", required=True, help="folder of .txt case files")
    parser.add_argument("--out", required=True, help="folder to write outputs into")
    parser.add_argument("--allow-changed", action="store_true",
                        help="resume even if prompts or knowledge base changed (not for study runs)")
    parser.add_argument("--conditions", nargs="+", choices=["A", "B", "C"], default=["A", "B"],
                        help="A plain advice, B full advisor, C optional ablation (checklist in one prompt)")
    parser.add_argument("--limit", type=int, default=None, help="only run the first N cases")
    parser.add_argument("--secular", action="store_true", help="secular-only sources for Condition B")
    parser.add_argument("--traditions", default=None,
                        help="comma-separated traditions for Condition B, e.g. confucian or stoic,behavioral "
                             "(for the moral-framework sensitivity test)")
    parser.add_argument("--force", action="store_true", help="rerun cases that already have output")
    args = parser.parse_args()

    llm = get_llm_client()
    allowed = None
    if args.secular:
        allowed = SECULAR_ONLY
    if args.traditions:
        allowed = {t.strip() for t in args.traditions.split(",") if t.strip()}
        unknown = allowed - set(ALL_TRADITIONS)
        if unknown:
            raise SystemExit(f"Unknown tradition(s): {sorted(unknown)}. Choose from {sorted(ALL_TRADITIONS)}.")
    rows = run_batch(
        args.cases, args.out, args.conditions, llm,
        allowed_traditions=allowed,
        limit=args.limit, force=args.force, allow_changed=args.allow_changed,
    )
    print(summarize(rows))
    if any(r["status"] != "ok" for r in rows):
        sys.exit(1)


if __name__ == "__main__":
    main()
