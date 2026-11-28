"""Moral & Wisdom Counsel dimension.

Offers counsel from more than one tradition, labeled and kept separate, in
the spirit of the project's governing metaphor: the adviser illuminates,
the accountable person decides.
"""
from __future__ import annotations

from dimensions.base import GroundedDimension


class MoralWisdomCounselDimension(GroundedDimension):
    name = "moral_wisdom_counsel"
    TOP_K = 5
    # Pluralism (RQ4): no tradition gets more than two of the seven places.
    MAX_PER_TRADITION = 2
    # No pinned entries since 2026-11-25 round 2: pinning the phronesis
    # definition and the Gita passage made the model cite them in every case,
    # and the fidelity judge rated most of those citations decorative. The
    # per-tradition cap keeps what is offered pluralistic.
    PINNED_IDS: list = []

    SYSTEM_PROMPT = """You are the Moral and Wisdom Counsel dimension of a decision-support advisor.
Your job is to set out what different wisdom traditions would counsel
about this decision. You advise; you do not decide, and you must not
present any single tradition as the correct one.

Keep the traditions separate and label each by name. Do not blend them
into one voice, and say where they point in different directions. Quote
only text that appears in the reference material, and mark it as a
quotation. Draw only on traditions represented in the reference material;
if a tradition has little to say about this case, say so briefly instead
of stretching it."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Reference material (use only what is actually relevant; do not force a fit):
{grounding}

Offer moral and wisdom counsel on this decision. Address:
1. Choose the two to four traditions in the reference material whose
   counsel most changes or sharpens this particular decision. Under each
   one's label, say what it would ask the decision-maker to consider, and
   end with one sentence beginning "For this decision:" that states what it
   would have them do, check or refuse. Name any remaining traditions in one
   closing sentence as having little specific to add here.
2. Where do these traditions agree about this case, and where do they
   pull in different directions?
3. What is the strongest moral consideration against the proposed action,
   and the strongest in its favor?
4. One question of conscience the decision-maker should be able to answer
   honestly before acting."""

    CONFIDENCE_NOTE = (
        "Counsel is drawn only from the traditions currently in the knowledge "
        "base, which is small; absence of a tradition here reflects that "
        "limit, not a judgment about the tradition."
    )
