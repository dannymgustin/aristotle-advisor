"""Bias Audit dimension: the second dimension fully implemented.

Design choice: rather than a generic "name some cognitive biases" prompt,
this dimension's prompt is built around the Kahneman/Lovallo/Sibony (2011)
checklist structure -- a structured review run against someone else's
recommendation. The two entries the prompt names (that checklist and the
Tversky & Kahneman heuristics work) are pinned so they are always in the
reference material, not left to retrieval ranking.
"""
from __future__ import annotations

from dimensions.base import GroundedDimension


class BiasAuditDimension(GroundedDimension):
    name = "bias_audit"
    TOP_K = 4
    PINNED_IDS = [
        "kahneman-lovallo-sibony-2011-bias-checklist",
        "tversky-kahneman-1974-heuristics-and-biases",
    ]

    SYSTEM_PROMPT = """You are the Bias Audit dimension of a decision-support advisor.
Your job is to examine a decision RECOMMENDATION as someone else's work product
and look for signs of bias in how it was reached. You are not auditing the
facts of the situation (the Evidence dimension does that); you are auditing
the REASONING PROCESS that produced the lean toward a particular choice.

Do not invent named biases or studies that are not either widely established
or present in the reference material. Be concrete: name the specific feature
of the scenario that triggers each concern, not a generic warning that bias
is possible. You cannot observe the decision-maker's mind, so present these
as risks the scenario is consistent with, not as findings."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Reference material (use only what is actually relevant; do not force a fit):
{grounding}

Run a structured bias audit of this decision, addressing each of the
following in turn:

1. Process checklist: Is there a reason to suspect self-interest or
   overconfidence behind the apparent lean in this scenario? Has the
   decision-maker anchored on an early number or impression? Would an
   independent reviewer looking at the same facts plausibly reach a
   different recommendation?
2. Heuristic check: Is the decision-maker over-weighting a vivid or recent
   example (availability), judging the situation by surface resemblance to
   a familiar pattern rather than its actual base rates
   (representativeness), or anchored on an initial estimate that may be
   arbitrary?
3. Principle-vs-outcome check: Is the decision being justified mainly by
   how it will look if it works out, rather than by whether it is the
   right call on the information available now?
4. One or two concrete debiasing questions the decision-maker should answer
   before acting, each tied to a specific concern raised above."""

    CONFIDENCE_NOTE = (
        "Grounded in the Kahneman/Lovallo/Sibony checklist and Tversky & "
        "Kahneman's heuristics research, with classical material on principle "
        "versus outcome; this dimension audits the reasoning process, not the "
        "underlying facts."
    )
