#!/usr/bin/env python3
"""Estimate the API cost of a batch before running it. No model is called.

    python -m tools.estimate_cost --cases cases_dev
    python -m tools.estimate_cost --cases cases --conditions A B C

Runs the real pipeline on every case with a counting stand-in for the
model, which returns filler text of a typical length for each kind of
step. That way the gates and the questions step see inputs of realistic
size (they include the dimension analyses). Token counts use a rough four
characters per token; output lengths are assumptions stated below. Prices
come from advisor/llm_client.py (list prices, which change). Treat the
result as a planning estimate and compare it with manifest.csv after a
real run.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from advisor.baseline import BaselineAdvisor
from advisor.factory import build_advisor
from advisor.llm_client import PRICES_PER_MTOK, LLMClient
from advisor.structured_baseline import StructuredBaselineAdvisor
from study.common import DEFAULT_STUDY_MODEL

# Assumed output tokens per step (about 1.35 tokens per English word).
OUTPUT_TOKENS = {"dimension": 650, "gate": 600, "questions": 250, "A": 1100, "C": 2600}
JUDGE_OUTPUT_TOKENS = 1400       # verdicts, evidence quotes, raised points
JUDGE_PROMPT_TOKENS = 900        # instructions and issue list
AGREEMENT_TOKENS = (600, 150)    # (input beyond the recommendation, output)
FIDELITY_TOKENS = (2500, 800)    # per B output: cited passages + analysis excerpts, output


def _tokens(text: str) -> int:
    return max(1, len(text) // 4)


class CountingClient(LLMClient):
    model_name = "estimate"

    def __init__(self):
        self.input_tokens = 0
        self.output_tokens = 0

    def complete(self, system_prompt, user_prompt):
        self._record_call()
        self.input_tokens += _tokens(system_prompt) + _tokens(user_prompt)
        if "dimension of a decision-support advisor" in system_prompt:
            n = OUTPUT_TOKENS["dimension"]
        elif "Questions Before Acting section" in system_prompt:
            n = OUTPUT_TOKENS["questions"]
        elif "section of a decision-support" in system_prompt:
            n = OUTPUT_TOKENS["gate"]
        elif "13. Reflection" in user_prompt:
            n = OUTPUT_TOKENS["C"]
        else:
            n = OUTPUT_TOKENS["A"]
        self.output_tokens += n
        return " ".join(["analysis"] * int(n / 1.35))


def _cost(model, tin, tout):
    pin, pout = PRICES_PER_MTOK[model]
    return tin / 1e6 * pin + tout / 1e6 * pout


def estimate(cases_dir: Path, conditions, advisor_model: str, judge_model: str):
    cases = [(p.stem, p.read_text(encoding="utf-8")) for p in sorted(cases_dir.glob("*.txt"))]
    rows = []
    for cid, text in cases:
        row = {"case_id": cid}
        for cond in conditions:
            c = CountingClient()
            if cond == "A":
                out = BaselineAdvisor(c).advise(text)
                output_tokens = _tokens(out)
            elif cond == "C":
                out = StructuredBaselineAdvisor(c).advise(text)
                output_tokens = _tokens(out)
            else:
                memo = build_advisor(c).build(text)
                output_tokens = sum(len(o.analysis) for o in memo.dimension_outputs.values()) // 4 + \
                    sum(len(g.content) for g in memo.gateway_result.all_gates()) // 4
            run_cost = _cost(advisor_model, c.input_tokens, c.output_tokens)
            judge_in = _tokens(text) + output_tokens + JUDGE_PROMPT_TOKENS
            judge_cost = _cost(judge_model, judge_in, JUDGE_OUTPUT_TOKENS)
            judge_cost += _cost(judge_model, AGREEMENT_TOKENS[0], AGREEMENT_TOKENS[1])
            if cond == "B":
                judge_cost += _cost(judge_model, *FIDELITY_TOKENS)
            row[cond] = {"calls": len(c.__dict__.get("calls", [])), "input_tokens": c.input_tokens,
                         "output_tokens": c.output_tokens, "run_usd": run_cost, "score_usd": judge_cost}
        rows.append(row)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", required=True)
    ap.add_argument("--conditions", nargs="+", default=["A", "B"], choices=["A", "B", "C"])
    ap.add_argument("--advisor-model", default="claude-sonnet-5-5")
    ap.add_argument("--judge-model", default=DEFAULT_STUDY_MODEL)
    a = ap.parse_args()
    rows = estimate(Path(a.cases), a.conditions, a.advisor_model, a.judge_model)
    if not rows:
        print(f"No .txt cases in {a.cases}")
        return 1
    print(f"{len(rows)} cases; advisor {a.advisor_model}, judge {a.judge_model}. Planning estimates only.\n")
    total_run = total_score = 0.0
    for cond in a.conditions:
        run = sum(r[cond]["run_usd"] for r in rows)
        score = sum(r[cond]["score_usd"] for r in rows)
        calls = rows[0][cond]["calls"]
        tin = sum(r[cond]["input_tokens"] for r in rows) / len(rows)
        print(f"Condition {cond}: {calls} calls per case, about {tin:,.0f} input tokens per case; "
              f"run ${run:.2f}, scoring ${score:.2f}")
        total_run += run
        total_score += score
    print(f"\nTotal: run ${total_run:.2f} + scoring ${total_score:.2f} = ${total_run + total_score:.2f}. "
          "Add about 30% for reruns and robustness checks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
