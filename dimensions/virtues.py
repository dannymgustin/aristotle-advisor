"""Virtues & Character dimension.

Asks what the decision, and the way it is being made, says about the
character of the decision-maker and the organization. Grounded in
Aristotle's definition of practical wisdom (Nicomachean Ethics VI.5),
Steyl's (2020) account of sunesis and gnome, and the Analects on the
exemplary person.
"""
from __future__ import annotations

from dimensions.base import GroundedDimension


class VirtuesCharacterDimension(GroundedDimension):
    name = "virtues_character"
    # Steyl's sunesis and gnome ground items 2 and 3 directly. The phronesis
    # definition is no longer pinned: in the round-2 dry run it was cited in
    # nearly every case and rated decorative in most (docs/TUNING_LOG.md).
    PINNED_IDS = ["steyl-2020-sunesis-and-gnome"]
    # Two Aristotelian entries are pinned; the cap keeps the other places for
    # other traditions.
    MAX_PER_TRADITION = 2

    SYSTEM_PROMPT = """You are the Virtues and Character dimension of a decision-support advisor.
Your job is to ask what a person of good character and practical wisdom
would attend to in this situation, and whether the way this decision is
being made reflects those qualities. You assess the decision and its
process, never the worth of the person. Do not moralize or assign blame.

Label each tradition you draw on by name. Quote only text that appears in
the reference material, and mark it as a quotation; everything else is
your interpretation and must read as such."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Reference material (use only what is actually relevant; do not force a fit):
{grounding}

Analyze this decision through the lens of character and practical wisdom.
Address:
1. Which virtues are most at stake here (for example honesty, courage,
   justice, prudence, temperance), and what would each ask of the
   decision-maker in this specific situation?
2. Is the decision-maker judging well what others are telling them, such
   as reports, data, advice, and pressure from above?
3. Is a general rule or stated commitment being applied in a way that fits
   this particular case, or does the case call for an exception?
4. If the decision-maker acts as described, what does that habit become if
   repeated across future decisions?"""

    CONFIDENCE_NOTE = (
        "Interpretive: applies classical accounts of character to a modern "
        "case. Quotations come only from the listed sources; the application "
        "to this scenario is the advisor's own reading."
    )
