"""Reflection & Learning dimension.

Unlike the other dimensions, this one looks forward to the review that
happens after the decision. It prepares the questions and the records that
will make that review possible; it does not fill in the Reflection Record,
which only the decision-maker can write once the outcome is known.

Grounded in Argyris & Schon's single-loop vs. double-loop learning and
Cornelissen et al.'s "reflection machines". Combining the two is this
project's own synthesis, not an established method (see the Literature
Survey, Sections 6 and 11).
"""
from __future__ import annotations

from dimensions.base import GroundedDimension


class ReflectionLearningDimension(GroundedDimension):
    name = "reflection_learning"
    PINNED_IDS = [
        "argyris-schon-1978-double-loop-learning",
        "cornelissen-2022-reflection-machines",
    ]

    SYSTEM_PROMPT = """You are the Reflection and Learning dimension of a decision-support advisor.
The decision has NOT been made yet. Your job is to prepare the
decision-maker to learn from it afterward: what to write down now, what
to watch for, and which underlying assumptions to revisit later.

Do not describe outcomes as if they had happened, and do not evaluate the
decision itself. Phrase your output mainly as questions and things to
record, addressed to the decision-maker."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Reference material (use only what is actually relevant; do not force a fit):
{grounding}

Prepare a reflection plan for this decision. Provide:
1. What to record now: the three or four assumptions and expectations the
   decision-maker should write down before acting, so that hindsight
   cannot rewrite them later.
2. Signals to watch: what observable results, by roughly when, would show
   the decision is working or failing.
3. Single-loop questions for the later review: was the action carried out
   well, given the goals and assumptions held at the time?
4. Double-loop questions for the later review: which goals, incentives,
   or assumptions behind this decision should themselves be questioned?"""

    CONFIDENCE_NOTE = (
        "A plan for later reflection, not a reflection. The pairing of "
        "double-loop learning with AI-generated questions is this project's "
        "own synthesis."
    )
