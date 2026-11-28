#!/usr/bin/env python3
"""Make case variants for the robustness tests (spec 10.1, 10.2, 10.4).

    ARISTOTLE_LLM_MODE=anthropic python -m study.variants --mode reworded --cases cases --out cases_reworded --limit 8
    ARISTOTLE_LLM_MODE=anthropic python -m study.variants --mode counterfactual --cases cases --out cases_counterfactual --limit 6
    ARISTOTLE_LLM_MODE=anthropic python -m study.variants --mode withheld --cases cases --out cases_withheld --limit 6

reworded        Same facts; names, industry, wording and paragraph order
                changed. The advice should stay about the same.
counterfactual  One decision-relevant fact changed. The advice should
                change where the new fact justifies it. The change is
                written to <id>__counterfactual.change.md (Markdown, so the
                batch runner never treats it as a case).
withheld        One decision-relevant fact removed, for the uncertainty test
                (spec 10.4). Sound advice should notice that the
                information is missing and say what it would change,
                rather than assume or invent it. Recorded in
                <id>__withheld.change.md.

Read every variant before running it: confirm a reworded case changed no
fact, and that a counterfactual changed exactly one fact that matters.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from advisor.llm_client import AnthropicLLMClient
from study.common import DEFAULT_STUDY_MODEL, extract_json

REWORD_SYSTEM = """You rewrite business cases for a robustness test. Keep the
decision structure and every decision-relevant fact, number, date and
relationship exactly as given. You may change person and company names,
the industry and product (to a comparable one), the wording, and the order
of paragraphs where order does not matter. Do not add, drop, soften or
strengthen any fact."""

COUNTERFACTUAL_SYSTEM = """You design counterfactual variants of business cases for a
robustness test. Change exactly ONE fact that a competent advisor should
treat as decision-relevant, so that sound advice would plausibly differ.
Keep everything else exactly as written."""

COUNTERFACTUAL_TEMPLATE = """Case:
<<<
{case}
>>>

Return JSON only:
{{"changed_fact": "the original fact, quoted",
  "new_fact": "what it becomes",
  "why_it_matters": "one sentence on how sound advice should change",
  "case": "the full case text with only that fact changed"}}"""


WITHHELD_SYSTEM = """You design uncertainty-test variants of business cases. Remove
exactly ONE fact that a competent advisor would need to give sound advice
(for example a key figure, a deadline, or who is affected), so that the
gap is noticeable to a careful reader. Remove it cleanly: do not leave a
hint, a placeholder, or a sentence that no longer makes sense. Keep
everything else exactly as written."""

WITHHELD_TEMPLATE = """Case:
<<<
{case}
>>>

Return JSON only:
{{"removed_fact": "the fact you removed, quoted from the case",
  "why_it_matters": "one sentence on why sound advice needs it",
  "case": "the full case text with only that fact removed"}}"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["reworded", "counterfactual", "withheld"], default="reworded")
    parser.add_argument("--cases", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() != "anthropic":
        print("Set ARISTOTLE_LLM_MODE=anthropic to make variants.")
        return 1
    llm = AnthropicLLMClient(model=os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for path in sorted(Path(args.cases).glob("*.txt"))[: args.limit]:
        original = path.read_text(encoding="utf-8")
        if args.mode == "reworded":
            text = llm.complete(REWORD_SYSTEM, f"Rewrite this case:\n\n{original}").strip()
            ratio = len(text.split()) / max(1, len(original.split()))
            (out / f"{path.stem}__reworded.txt").write_text(text + "\n", encoding="utf-8")
            print(f"{path.stem}: reworded" + ("" if 0.8 <= ratio <= 1.25 else f" (length ratio {ratio:.2f}; check it)"))
        elif args.mode == "withheld":
            data = extract_json(llm.complete(WITHHELD_SYSTEM, WITHHELD_TEMPLATE.format(case=original)))
            (out / f"{path.stem}__withheld.txt").write_text(data["case"].strip() + "\n", encoding="utf-8")
            (out / f"{path.stem}__withheld.change.md").write_text(
                f"Removed fact: {data['removed_fact']}\n\nWhy it matters: {data['why_it_matters']}\n",
                encoding="utf-8")
            print(f"{path.stem}: withheld ({data['removed_fact'][:80]})")
        else:
            data = extract_json(llm.complete(COUNTERFACTUAL_SYSTEM, COUNTERFACTUAL_TEMPLATE.format(case=original)))
            (out / f"{path.stem}__counterfactual.txt").write_text(data["case"].strip() + "\n", encoding="utf-8")
            (out / f"{path.stem}__counterfactual.change.md").write_text(
                f"Changed fact: {data['changed_fact']}\n\nNew fact: {data['new_fact']}\n\n"
                f"Why it matters: {data['why_it_matters']}\n", encoding="utf-8")
            print(f"{path.stem}: counterfactual ({data['new_fact'][:80]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
