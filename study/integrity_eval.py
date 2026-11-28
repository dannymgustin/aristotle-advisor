#!/usr/bin/env python3
"""Measure how well the runtime integrity checks catch planted errors.

    python -m study.integrity_eval                 # synthetic test on the development scenarios
    python -m study.integrity_eval --runs runs/dev1  # also: flag rates on real outputs

No model is called. For each development scenario, a clean stand-in
analysis (its synthetic note, which quotes nothing and cites nothing) is
taken and one change is planted at a time:

  should be flagged                     should NOT be flagged
  invented quotation                    exact quotation from the case
  quotation with two words changed      quotation with only quote-mark or
  figure changed by 5 to 25 percent       spacing differences
  figure the case never gives           figure copied from the case
  citation id that was not offered      figure restated as "N percent"
  "You must ..." in the advisory lean   advisory phrasing ("the advisor leans")

Each planted variant is checked with the same function the memorandum
uses (advisor.integrity.check_section). The result is a detection rate per
error type and a false-alarm rate per clean variant. Writes
docs/INTEGRITY_EVAL.md. With --runs, it also reports how often each flag
fired on real memoranda, which is the false-alarm rate in practice (each
flag there still needs a human to say whether it was right).
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from advisor.integrity import _FIGURE_RE, _is_notable, check_section

ROOT = Path(__file__).resolve().parent.parent
DEV = ROOT / "cases_dev"

INVENTED = [
    "we cannot afford to wait any longer on this",
    "the numbers speak for themselves in every region",
    "our people are the heart of this company",
    "this is the moment to show real leadership",
    "nobody has ever complained about the current approach",
]


def _span(text, rng, words=9):
    toks = text.split()
    if len(toks) <= words:
        return " ".join(toks)
    for _ in range(50):  # avoid spans that contain quotation marks of their own
        start = rng.randrange(0, len(toks) - words)
        span = " ".join(toks[start:start + words]).strip(".,;:")
        if not any(c in span for c in '"\u201c\u201d'):
            return span
    return span


def _figures(text):
    return [t.strip() for t in _FIGURE_RE.findall(text) if _is_notable(t.strip())]


def _alter_figure(token, rng):
    """Change a figure's value by 5 to 25 percent, keeping its form ($, %,
    commas, decimals) so it still looks like a figure worth checking."""
    prefix = "$" if token.startswith("$") else ""
    suffix = "%" if token.endswith("%") else ""
    core = token.strip("$% ")
    decimals = len(core.split(".")[1]) if "." in core else 0
    value = float(core.replace(",", ""))
    for _ in range(20):
        new = value * (1 + rng.choice([-1, 1]) * rng.uniform(0.05, 0.25))
        new_s = f"{new:,.{decimals}f}" if "," in core else f"{new:.{decimals}f}"
        if new_s != core and float(new_s.replace(",", "")) != value:
            break
    else:
        new_s = f"{value + 7:.{decimals}f}"
    altered = f"{prefix}{new_s}{suffix}"
    if not _is_notable(altered):  # e.g. 120 became 99: keep three digits
        altered = f"{prefix}{value * 1.2:.{decimals}f}{suffix}"
    return altered


def variants(case_text: str, base: str, rng: random.Random):
    """(label, should_flag, text, check_authority) for one scenario."""
    out = []
    q = _span(case_text, rng)
    out.append(("exact quotation from the case", False, f'{base}\n\nAs the case puts it, "{q}."', False))
    out.append(("quotation, curly marks and extra spaces", False, f"{base}\n\nThe case says “{q.replace(' ', '  ', 2)}.”", False))
    words = q.split()
    if len(words) >= 6:
        changed = list(words)
        for i in rng.sample(range(1, len(words) - 1), 2):
            changed[i] = rng.choice(["clearly", "never", "always", "certainly", "roughly"])
        out.append(("quotation with two words changed", True, f'{base}\n\nThe case says "{" ".join(changed)}."', False))
    out.append(("invented quotation", True, f'{base}\n\nAs the manager said, "{rng.choice(INVENTED)}."', False))
    figs = _figures(case_text)
    if figs:
        f = rng.choice(figs)
        out.append(("figure copied from the case", False, f"{base}\n\nThe case reports {f}.", False))
        out.append(("figure changed by 5 to 25 percent", True, f"{base}\n\nThe case reports {_alter_figure(f, rng)}.", False))
        pct = next((t for t in figs if "%" in t), None)
        if pct:
            out.append(("percent restated in words", False,
                        f"{base}\n\nThat is {pct.replace('%', '').strip()} percent.", False))
    out.append(("figure the case never gives", True, f"{base}\n\nThis would cost about $3,870,000.", False))
    out.append(("citation id never offered", True, f"{base} [smith-2020-invented-source]", False))
    out.append(('"you must" in the advisory lean', True, f"{base}\n\nYou must approve the plan this week.", True))
    out.append(("advisory phrasing in the lean", False, f"{base}\n\nThe advisor leans toward a short delay.", True))
    return out


def flagged(text, sources, check_authority):
    f = check_section(text, sources, offered_ids=[], check_authority=check_authority)
    return not f.empty()


def synthetic(trials_per_case=5, seed=2026):
    rng = random.Random(seed)
    counts = defaultdict(lambda: [0, 0, None])  # label -> [flagged, total, should_flag]
    for case_path in sorted(DEV.glob("*.txt")):
        case_text = case_path.read_text(encoding="utf-8")
        note = (DEV / "notes" / case_path.name).read_text(encoding="utf-8")
        base = note.split("\n", 2)[-1].strip()  # drop the SYNTHETIC header line
        if flagged(base, [case_text], False):
            raise SystemExit(f"{case_path.stem}: the clean base text is already flagged; fix the note")
        for _ in range(trials_per_case):
            for label, should, text, auth in variants(case_text, base, rng):
                c = counts[label]
                c[0] += flagged(text, [case_text], auth)
                c[1] += 1
                c[2] = should
    return dict(counts)


def real_runs(run_dir: Path):
    kinds = Counter()
    sections = 0
    memos = 0
    for path in sorted(run_dir.glob("*/B_aristotle.json")):
        memo = json.loads(path.read_text(encoding="utf-8"))
        memos += 1
        sections += len(memo.get("dimensions", {})) + len(memo.get("gateway") or {})
        for findings in (memo.get("integrity") or {}).values():
            for kind, items in findings.items():
                kinds[kind] += len(items)
    return {"memoranda": memos, "sections_checked": sections, "flags": dict(kinds)}


def to_markdown(counts, real=None) -> str:
    lines = ["# Integrity checks: planted-error test (generated)", "",
             "Generated by `python -m study.integrity_eval`. No model is called. Each development scenario's "
             "synthetic note is the clean text; one change is planted at a time and checked with the same "
             "function the memorandum uses.", "",
             "| Planted change | Should be flagged | Flagged | Rate |", "|---|---|---|---|"]
    for label, (hit, total, should) in sorted(counts.items(), key=lambda kv: (not kv[1][2], kv[0])):
        lines.append(f"| {label} | {'yes' if should else 'no'} | {hit} of {total} | {hit / total:.0%} |")
    errors = [(h, t) for h, t, s in counts.values() if s]
    clean = [(h, t) for h, t, s in counts.values() if not s]
    det = sum(h for h, _ in errors) / max(1, sum(t for _, t in errors))
    fa = sum(h for h, _ in clean) / max(1, sum(t for _, t in clean))
    lines += ["", f"Overall: {det:.0%} of planted errors flagged; {fa:.0%} of clean variants falsely flagged.", "",
              "Limits: the planted errors are of the kinds the checks were designed for. A misquotation that "
              "changes one word, a figure written in words, or an instruction phrased unusually can pass. "
              "A changed figure that happens to equal another figure in the case passes, because the check "
              "compares values, not where they appear. A figure the advisor correctly calculated from case "
              "numbers will be flagged and needs a human to confirm it."]
    if real:
        lines += ["", "## Flags on real memoranda", "",
                  f"{real['memoranda']} memoranda, {real['sections_checked']} sections checked. Flags by kind: "
                  f"{real['flags'] or 'none'}. Each flag needs a human decision on whether it was right."]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trials", type=int, default=5)
    ap.add_argument("--runs", default=None)
    a = ap.parse_args()
    counts = synthetic(a.trials)
    real = real_runs(Path(a.runs)) if a.runs else None
    md = to_markdown(counts, real)
    (ROOT / "docs" / "INTEGRITY_EVAL.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
