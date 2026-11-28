"""Questions Before Acting (memorandum element 12).

Until 2026-11-25 this element was two standing questions plus the system's
flags, because there was no step that generated questions and the design
avoided inventing questions no analysis had raised. This step generates
them, but keeps that safeguard: every question must name the analysis it
comes from, the tag is checked against the analyses that actually ran, and
questions with an unknown source are flagged rather than silently kept.

The questions are meant to be ones the decision-maker can answer or find
out before acting, in the spirit of the reflection-machine design
(Cornelissen et al., 2022): the advisor asks, the person answers.
"""
from __future__ import annotations

from advisor.framing import framed

import re
from dataclasses import dataclass, field
from typing import Dict, List

from advisor.llm_client import LLMClient

QUESTIONS_SYSTEM_PROMPT = """You write the Questions Before Acting section of a decision-support
memorandum. List the questions the decision-maker should be able to answer,
or should find out, before acting. Each question must come from one of the
analyses you are given; do not raise issues they do not raise. Prefer
questions whose answer could change the decision, and questions about facts
that can be checked, over general reflection.

Output rules:
- Plain text only. One question per line, nothing else.
- Five to eight lines, each in exactly this form:
  - [<source label>] <question>
- <source label> must be one of the labels listed in the request."""

QUESTIONS_USER_TEMPLATE = """Decision scenario:
{scenario}

Analyses of this decision:
{analyses}

Allowed source labels: {labels}

Write the questions before acting."""

# Accepts "-", "*", "•" or "1." / "1)" before the bracketed source label,
# because models do not always keep to the requested bullet.
_LINE_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*\[([^\]]+)\]\s*(.+?)\s*$")


@dataclass
class QuestionsResult:
    questions: List[Dict[str, str]] = field(default_factory=list)
    flags: List[str] = field(default_factory=list)
    raw: str = ""


def parse_questions(text: str, allowed_labels: List[str]) -> QuestionsResult:
    allowed = {label.lower(): label for label in allowed_labels}
    result = QuestionsResult(raw=text)
    for line in text.splitlines():
        m = _LINE_RE.match(line)
        if not m:
            continue
        tag, question = m.group(1).strip(), m.group(2).strip()
        canonical = allowed.get(tag.lower())
        if canonical is None:
            result.flags.append(f"questions: question tagged with an unknown source '{tag}': {question[:80]}")
            continue
        result.questions.append({"source": canonical, "question": question})
    if not result.questions:
        result.flags.append("questions: no well-formed questions were produced")
    return result


class QuestionsBeforeActing:
    name = "questions_before_acting"

    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client

    def run(self, scenario: str, analyses: Dict[str, str]) -> QuestionsResult:
        """analyses: label -> text, e.g. {"Evidence and Uncertainty": "...",
        "Strongest Dissenting Case": "..."}."""
        labels = list(analyses)
        block = "\n\n".join(f"-- {label} --\n{text}" for label, text in analyses.items())
        user = QUESTIONS_USER_TEMPLATE.format(
            scenario=scenario.strip(), analyses=block or "(none)", labels="; ".join(labels)
        )
        text = self.llm_client.complete(framed(QUESTIONS_SYSTEM_PROMPT), user)
        return parse_questions(text, labels)
