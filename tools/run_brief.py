#!/usr/bin/env python3
"""Run the Aristotle Brief (version 2) on one or more case files.

    python tools/run_brief.py cases_dev/retail_closure.txt
    python tools/run_brief.py --cases cases_dev --out runs/brief_dev

Writes <case>.brief.txt and <case>.brief.json into --out (default runs/brief_dev)
and prints the cost. Uses the live model when ARISTOTLE_LLM_MODE=anthropic and
ANTHROPIC_API_KEY are set, otherwise the mock. Never touches the study's runs.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from advisor.brief import build_brief_advisor  # noqa: E402
from advisor.llm_client import get_llm_client  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help="case .txt files")
    ap.add_argument("--cases", help="a folder of case .txt files")
    ap.add_argument("--out", default="runs/brief_dev")
    args = ap.parse_args()
    files = [Path(f) for f in args.files]
    if args.cases:
        files += sorted(Path(args.cases).glob("*.txt"))
    if not files:
        ap.error("give case files or --cases")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    llm = get_llm_client()
    print(f"Model: {getattr(llm, 'model_name', '?')} (mode {os.environ.get('ARISTOTLE_LLM_MODE') or 'mock'})")
    advisor = build_brief_advisor(llm)
    for f in files:
        t0 = time.time()
        brief = advisor.build(f.read_text(encoding="utf-8"))
        (out / f"{f.stem}.brief.txt").write_text(brief.to_text(), encoding="utf-8")
        (out / f"{f.stem}.brief.json").write_text(json.dumps(brief.to_dict(), indent=2), encoding="utf-8")
        flags = sum(len(v) for v in brief.integrity.values())
        print(f"{f.stem}: {len(brief.issues)} issues, challenge {brief.challenge.get('effect') or 'n/a'}, "
              f"{len(brief.to_text().split())} words, {flags} integrity flags, {time.time() - t0:.0f}s"
              + (f", problems: {brief.problems}" if brief.problems else ""))
    u = llm.usage()
    cost = u.get("estimated_cost_usd")
    print(f"{u['calls']} calls, estimated cost {'unknown' if cost is None else '$%.2f' % cost}. Written to {out}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
