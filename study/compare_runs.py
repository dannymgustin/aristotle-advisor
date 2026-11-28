#!/usr/bin/env python3
"""Compare two scored runs of the same cases, for prompt tuning.

    python -m study.compare_runs runs/dev1 runs/dev2 --condition B

Use on the development scenarios only. After changing a prompt, rerun the
development set into a new folder, score it, and compare: per-dimension
explicit-issue recall, PJAS components, words judged, and integrity flags.
With eight scenarios, differences under about 0.1 are within run-to-run
noise; check study/reliability.py stability before trusting a small gain.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from study.analyze import SCORE, case_components


def _read(path: Path):
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def summarize(run_dir: Path, condition: str):
    issues = [r for r in _read(run_dir / "issue_scores.csv") if r["condition"] == condition]
    outputs = [r for r in _read(run_dir / "output_scores.csv") if r["condition"] == condition]
    comps = case_components(issues, outputs)
    by_dim = defaultdict(list)
    for r in issues:
        if r["explicit"] in ("True", True):
            by_dim[r["dimension"]].append(SCORE[r["verdict"]])
    flags = 0
    for path in run_dir.glob("*/B_aristotle.json"):
        integ = json.loads(path.read_text(encoding="utf-8")).get("integrity") or {}
        flags += sum(len(v) for f in integ.values() for v in f.values())

    def mean(key):
        vals = [c[key] for c in comps.values() if c[key] is not None]
        return float(np.mean(vals)) if vals else None
    return {"cases": len(comps), "recall_explicit_macro": mean("recall_explicit_macro"),
            "precision": mean("precision"), "reasoning": mean("reasoning"), "pjas_core": mean("pjas_core"),
            "by_dimension": {d: float(np.mean(v)) for d, v in sorted(by_dim.items())},
            "integrity_flags": flags if condition == "B" else None}


def to_markdown(a, b, name_a, name_b) -> str:
    def f(x):
        return "n/a" if x is None else f"{x:.3f}"

    def d(x, y):
        return "n/a" if x is None or y is None else f"{y - x:+.3f}"
    lines = [f"# {name_a} vs {name_b}", "", f"| Measure | {name_a} | {name_b} | Change |", "|---|---|---|---|"]
    for key in ("cases", "recall_explicit_macro", "precision", "reasoning", "pjas_core", "integrity_flags"):
        x, y = a.get(key), b.get(key)
        if isinstance(x, int) or isinstance(y, int):
            lines.append(f"| {key} | {x} | {y} | |")
        else:
            lines.append(f"| {key} | {f(x)} | {f(y)} | {d(x, y)} |")
    lines += ["", "| Dimension (explicit-issue recall) | " + name_a + " | " + name_b + " | Change |", "|---|---|---|---|"]
    for dim in sorted(set(a["by_dimension"]) | set(b["by_dimension"])):
        x, y = a["by_dimension"].get(dim), b["by_dimension"].get(dim)
        lines.append(f"| {dim} | {f(x)} | {f(y)} | {d(x, y)} |")
    lines += ["", "Development scenarios only. Small changes are likely noise."]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_a")
    ap.add_argument("run_b")
    ap.add_argument("--condition", default="B", choices=["A", "B", "C"])
    a = ap.parse_args()
    ra, rb = Path(a.run_a), Path(a.run_b)
    print(to_markdown(summarize(ra, a.condition), summarize(rb, a.condition), ra.name, rb.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
