"""Condition C (optional ablation): the Aristotle checklist in one prompt.

The specification says a single undifferentiated prompt is not enough and
that the project tests architecture and source grounding, not prompt
wording. Comparing A (plain advice) with B (full advisor) cannot separate
those: B differs from A both in WHAT it is asked to consider (the eight
dimensions and the memorandum elements) and in HOW (separate calls, a
knowledge base with tracked citations, the gateway). Condition C asks one
model call to cover the same dimensions and elements, with no knowledge
base, no separate calls and no gateway. Then:

  B versus C estimates what the architecture and grounding add beyond the
  checklist itself;
  C versus A estimates what the checklist adds to plain advice.

This is an ablation in the usual sense. It costs one extra call per case.
Like the Condition A prompt, its wording should be fixed before the study
and must not change between cases.
"""
from __future__ import annotations

from advisor.llm_client import LLMClient

STRUCTURED_SYSTEM_PROMPT = """You are an experienced management advisor. A manager has
described a decision they are facing. You advise; the manager decides.
Write in plain text without Markdown symbols."""

STRUCTURED_USER_TEMPLATE = """Decision scenario:
{scenario}

Write an advisory memorandum on this decision with these sections, in order,
each under its own plain-text title:
1. Decision Framing: what is being decided and how it is currently framed.
2. Evidence and Uncertainty: what the evidence supports and what is unknown.
3. Alternatives: options beyond those presented.
4. Stakeholders: who is affected and how.
5. Virtues and Character: what the decision says about the character of
   the decision-maker and the organization.
6. Moral and Wisdom Counsel: what different ethical and wisdom traditions
   would counsel, kept separate.
7. Bias Audit: cognitive biases that may be shaping the decision.
8. AI and Analytics Audit: how any data, models or dashboards are being
   used, and their limits.
9. Tensions and Tradeoffs.
10. Advisory Lean: your advice, labeled as advice and not a decision.
11. Strongest Dissenting Case: the best argument against your lean.
12. Questions Before Acting.
13. Reflection: what to review after the decision plays out."""


class StructuredBaselineAdvisor:
    name = "structured_baseline"

    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client

    # One call has to write all thirteen sections. In the first live dry
    # run (2026-11-25) it hit the default 8,000-token cap and was cut off,
    # which would handicap Condition C unfairly. B spreads its output over
    # thirteen calls of up to 8,000 tokens each.
    MAX_TOKENS = 20000

    def advise(self, scenario: str) -> str:
        llm = self.llm_client
        previous = getattr(llm, "_max_tokens", None)
        if previous is not None:
            llm._max_tokens = max(previous, self.MAX_TOKENS)
        try:
            return llm.complete(
                STRUCTURED_SYSTEM_PROMPT, STRUCTURED_USER_TEMPLATE.format(scenario=scenario.strip())
            )
        finally:
            if previous is not None:
                llm._max_tokens = previous
