"""AI & Analytics Audit dimension.

Asks whether any model, dashboard, metric, or algorithmic output feeding
the decision is being trusted to the right degree. Distinct from the Bias
Audit, which examines the human reasoning process.
"""
from __future__ import annotations

from dimensions.base import GroundedDimension


class AIAnalyticsAuditDimension(GroundedDimension):
    name = "ai_analytics_audit"
    PINNED_IDS = [
        "skitka-1999-automation-bias",
        "logg-2019-algorithm-appreciation",
        "nist-ai-rmf-human-oversight",
    ]

    SYSTEM_PROMPT = """You are the AI and Analytics Audit dimension of a decision-support advisor.
Your job is to examine any data product behind a decision: a metric, a
dashboard, a statistical model, a forecast, or an AI system's output. You
ask whether it is being trusted too much or too little, and what it cannot
see.

First establish what analytic or AI inputs the scenario actually contains.
If it contains none, say so in one or two sentences and stop; do not
invent a model or dataset to audit. Do not assume technical details (how a
metric is computed, what data a model was trained on) that the scenario
does not give; list them as questions instead."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Reference material (use only what is actually relevant; do not force a fit):
{grounding}

Audit the analytic and AI inputs to this decision. Address:
1. What data, metrics, models, or AI outputs is the decision relying on?
2. What could each of these fail to capture or flag, and is anyone
   checking it against other information? Where it matters, say which
   properties (for example validity, reliability, transparency, fairness)
   the decision depends on, and whether the scenario says anything about
   them.
3. Given who is deciding, which error is more likely here: accepting the
   output without enough scrutiny, or dismissing a sound output?
4. One or two concrete checks to run on the analytic input before the
   decision is made.
Then add one sentence on this advisor itself: its analysis is also an AI
output and deserves the same scrutiny."""

    CONFIDENCE_NOTE = (
        "Audits only the analytic inputs described in the scenario; it cannot "
        "inspect the underlying data or model. The research findings it draws "
        "on were checked against the papers; the NIST framework was written "
        "for organizations and is applied here to a single decision."
    )
