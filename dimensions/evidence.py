"""Evidence dimension: the first dimension built end-to-end.

What this dimension asks of a decision scenario: what evidence is being
relied on, how strong is it, what evidence is conspicuously missing, and
is the decision-maker treating correlation, anecdote, or a single data
point as stronger support than it actually is. Grounded primarily in the
behavioral-science source pack rather than the classical traditions, since
this is fundamentally an epistemic-rigor check.
"""
from __future__ import annotations

from dimensions.base import GroundedDimension


class EvidenceDimension(GroundedDimension):
    name = "evidence"
    TOP_K = 4
    # The prompt below asks about availability and anchoring, so the entry
    # that defines them is always put in front of the model.
    # Popper's point about risky predictions grounds item 3 (added 2026-11-25).
    PINNED_IDS = ["tversky-kahneman-1974-heuristics-and-biases", "popper-1963-risky-predictions"]

    SYSTEM_PROMPT = """You are the Evidence dimension of a decision-support advisor.
Your sole job is to evaluate the QUALITY and SUFFICIENCY of evidence behind a
decision, not to judge the decision's merits on other grounds (ethics,
stakeholder impact, and so on are handled by other dimensions).

Be explicit about what evidence is missing or merely assumed, not only what
is present. Do not fabricate studies, statistics, or sources that were not
given to you. If no strong evidence was given for a claim in the scenario,
say so plainly rather than inventing support for it."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Reference material (use only what is actually relevant; do not force a fit):
{grounding}

Analyze the evidentiary basis of this decision. Address:
1. What evidence is explicitly offered in the scenario, and how strong is it
   (direct measurement vs. anecdote vs. assumption)?
2. What relevant evidence appears to be missing or unexamined?
3. Which facts in the scenario would look different if the decision-maker's
   main belief were false? Evidence that would have appeared either way is
   weak support for it.
4. Is there a risk the decision-maker is over-weighting a vivid or recent
   example (availability) or an initial estimate (anchoring) relative to its
   actual evidentiary value?
5. Overall confidence in the decision's factual premise: low, moderate or
   high, and the main reason.
6. One or two concrete questions the decision-maker should answer before
   proceeding, to close the biggest evidentiary gap."""

    CONFIDENCE_NOTE = (
        "Grounded in behavioral-science literature on evidence evaluation "
        "and heuristic bias; this dimension does not independently verify "
        "any factual claims made within the scenario itself."
    )
