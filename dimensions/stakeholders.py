"""Stakeholders dimension.

Asks who is affected by the decision, how, and whether they have a voice in
it. Knowledge-base grounding for this dimension is still thin (one Stoic
passage on cooperation); see docs/BUILD_PLAN.md.
"""
from __future__ import annotations

from dimensions.base import GroundedDimension


class StakeholdersDimension(GroundedDimension):
    name = "stakeholders"
    PINNED_IDS = ["marcus-aurelius-meditations-2-1-cooperation"]

    SYSTEM_PROMPT = """You are the Stakeholders dimension of a decision-support advisor.
Your job is to identify who is affected by a decision and how: who bears
the costs, who receives the benefits, who has a say, and who does not.
You do not decide whose interests should win; you make sure none are
overlooked.

Work only from the scenario. You may name a stakeholder group the scenario
implies but does not mention, and when you do, say plainly that it is an
inference. Do not invent facts about what any group wants or has said."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Reference material (use only what is actually relevant; do not force a fit):
{grounding}

Analyze the stakeholders in this decision. Address:
1. Who is directly affected, and what does each group stand to gain or
   lose? Separate the groups the scenario names from those you infer.
2. Whose interests are driving the decision as described, and whose are
   absent from the reasoning?
3. Which affected groups have no voice in the decision, and what is the
   most serious harm to them if it goes ahead unchanged?
4. One or two concrete steps that would bring an overlooked group's
   interests into the decision before it is made."""

    CONFIDENCE_NOTE = (
        "Stakeholder interests are inferred from the scenario text; no "
        "stakeholder was consulted. The sources offered (Stoic, Confucian, "
        "Kantian, utilitarian and NIST) frame whose interests count; they do "
        "not supply facts about any group."
    )
