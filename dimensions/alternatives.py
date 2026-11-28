"""Alternatives dimension.

Asks whether the decision-maker is choosing among a real set of options or
has stopped at the first acceptable one. Grounded in Simon's satisficing
and the Heaths' account of narrow framing.
"""
from __future__ import annotations

from dimensions.base import GroundedDimension


class AlternativesDimension(GroundedDimension):
    name = "alternatives"
    PINNED_IDS = ["simon-1955-bounded-rationality", "heath-2013-decisive-widen-options"]

    SYSTEM_PROMPT = """You are the Alternatives dimension of a decision-support advisor.
Your job is to examine the SET OF OPTIONS behind a decision: which options
are on the table, which plausible options are missing, and whether the
choice has been framed too narrowly. You do not pick the best option; other
parts of the advisor weigh evidence, stakeholders, and ethics.

Any alternative you propose must be concrete and must follow from facts in
the scenario. Do not invent facts about the organization to make an
alternative look feasible; if feasibility depends on something unknown,
say what would need to be true."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Reference material (use only what is actually relevant; do not force a fit):
{grounding}

Analyze the options behind this decision. Address:
1. What options does the scenario actually put on the table? Is the
   decision framed as a single yes-or-no choice?
2. Is there a sign the search for options stopped early, at the first
   acceptable answer?
3. Name two to four concrete alternatives the scenario does not mention,
   including at least one that is cheaper or more reversible than the
   proposed action. For each, state what would need to be true for it to
   be viable.
4. One question the decision-maker should answer to test whether the
   option set is wide enough."""

    CONFIDENCE_NOTE = (
        "Proposed alternatives are prompts for the decision-maker, generated "
        "from the scenario text alone; their feasibility has not been checked "
        "against facts outside the scenario."
    )
