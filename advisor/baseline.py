"""Condition A: a conventional AI advisor with no Aristotle framework.

The validation study compares this against the full advisor (Condition B)
using the same underlying model. It is one plain model call: no knowledge
base, no dimensions, no gates.

RESEARCH-DESIGN NOTE: the wording of this prompt affects the comparison. A
deliberately weak baseline would inflate the advisor's apparent benefit, so
this prompt asks for a competent, complete answer in ordinary terms. The
sponsor should approve the wording before the study runs, and it must not
change between cases once the study has started.
"""
from __future__ import annotations

from advisor.llm_client import LLMClient

BASELINE_SYSTEM_PROMPT = """You are an experienced management advisor. A manager has
described a decision they are facing. Give your analysis of the situation
and your advice. Write in plain text without Markdown symbols."""

BASELINE_USER_TEMPLATE = """Decision scenario:
{scenario}

Please analyze this decision and advise the manager."""


class BaselineAdvisor:
    name = "baseline"

    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client

    def advise(self, scenario: str) -> str:
        return self.llm_client.complete(
            BASELINE_SYSTEM_PROMPT, BASELINE_USER_TEMPLATE.format(scenario=scenario.strip())
        )
