#!/usr/bin/env python3
"""Command-line demo: run one decision scenario through the full pipeline
(knowledge base -> eight dimensions -> Spinoza-Popper Gateway -> 14-element
memorandum) and print the result.

Usage:
    python run_demo.py
    python run_demo.py "Your own decision scenario text here."
    python run_demo.py --secular "Your scenario."

Runs against the mock model by default (no API key, no cost). Set
ARISTOTLE_LLM_MODE=anthropic and ANTHROPIC_API_KEY to use a real model.
"""
from __future__ import annotations

import sys

from advisor.factory import build_advisor
from advisor.llm_client import get_llm_client
from knowledge_base.traditions import SECULAR_ONLY

DEFAULT_SCENARIO = (
    "A regional retail chain's VP of Operations wants to close three "
    "underperforming stores based on a single quarter of declining "
    "foot-traffic counts, without having examined whether a nearby road "
    "construction project might be a temporary cause. Closing the stores "
    "would eliminate 47 jobs. The VP has been publicly committed to "
    "'data-driven' decision-making since taking the role six months ago "
    "and is under pressure from the board to show cost discipline."
)


def main() -> None:
    args = sys.argv[1:]
    secular = "--secular" in args
    args = [a for a in args if a != "--secular"]
    scenario = " ".join(args) if args else DEFAULT_SCENARIO

    llm = get_llm_client()
    builder = build_advisor(llm, allowed_traditions=SECULAR_ONLY if secular else None)
    memo = builder.build(scenario, on_step=lambda label: print(f"... {label}", file=sys.stderr))
    print(memo.to_text())

    usage = llm.usage()
    cost = usage["estimated_cost_usd"]
    print(
        f"[{usage['calls']} model calls, {usage['input_tokens']} input tokens, "
        f"{usage['output_tokens']} output tokens, model {usage['model']}, "
        f"estimated cost {'unknown' if cost is None else f'${cost:.2f}'}]",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
