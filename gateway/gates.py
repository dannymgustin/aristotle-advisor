"""The four gates of the Spinoza-Popper Gateway.

IMPORTANT DESIGN CAVEAT (carried forward from the Literature Survey, Doc I):
this four-gate structure is this project's own original synthesis. It
borrows vocabulary from Spinoza's three kinds of knowledge (Ethics, Part II,
Prop. 40, Schol. 2) and from Popper's falsificationism (Conjectures and
Refutations, Chapter 1), but neither Spinoza nor Popper proposed this
pipeline, and the gate ORDER here does not track Spinoza's own ranking.
Spinoza ranks intuitive knowledge (his "third kind") ABOVE reason (his
"second kind"): "The highest endeavour of the mind, and the highest virtue
is to understand things by the third kind of knowledge" (Ethics, Part V,
Prop. 25). This Gateway places "third kind judgment" as the final gate,
AFTER reasoned grounding and after a Popperian challenge that does not
appear in Spinoza at all. That ordering is a deliberate design choice
(integrated judgment as a closing act, not a replacement for reasoning),
but it adapts Spinoza's vocabulary; it does not reproduce his philosophy.
Any user-facing or academic description must say so.

SOURCE GROUNDING (2026-11-25): each gate is now grounded like a dimension.
It is offered the knowledge-base entries its method comes from (PINNED_IDS),
filtered by the user's tradition selection, and its citations are tracked
the same way. Before this change the Gateway named Spinoza and Popper but
no Popper text was in the knowledge base at all.

Each gate also produces exactly the memorandum element it feeds:
  Gate 1 -> Decision Framing
  Gate 2 -> Tensions and Tradeoffs
  Gate 3 -> Strongest Dissenting Case (with a parsed list of challenged claims)
  Gate 4 -> Advisory Lean (with a parsed confidence level)

ERROR-ACCUMULATION SAFEGUARD: Chen et al. (2024) document an "accumulative
effect" in sequential multi-step LLM pipelines, where an early mistake
propagates through later steps. The Gateway guards against that in two
ways: (1) every gate receives the ORIGINAL scenario text, not only the
previous gate's output; and (2) Gate 3 must list the specific claims it
tests in a fixed format that is parsed and stored, and Gate 4 must say
whether those challenges changed the lean, so a propagated error has an
explicit, inspectable chance to be caught.
"""
from __future__ import annotations

from advisor.framing import framed
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from advisor.llm_client import LLMClient
from dimensions.base import DimensionOutput, GroundedDimension
from knowledge_base.schema import KnowledgeEntry


GATE_OUTPUT_RULES = """Output rules:
- Plain text only. No Markdown symbols such as # headings or ** bold.
- Aim for 300 to 500 words. Finish your last sentence.
- Your text is printed inside a memorandum whose reader has never heard of
  "gates". Do not title your answer with a gate number, and refer to earlier
  steps as "the initial framing", "the reasoned synthesis", and "the
  dissenting case".
- Keep three things distinct: facts the case states, points made in the
  analyses you were given, and your own inferences. Write inferences as
  inferences. Do not invent figures, names, dates or events.
- Put words in quotation marks only if they are copied exactly from the case
  or the reference material, and copy them exactly. Do not use quotation
  marks for your own phrases or for a summary of an earlier step.
- If reference material is given and you rely on an item, put its bracketed
  id right after the sentence, exactly as given. Only cite ids you were
  given, and only when you used the item.
- If any input you were given is marked [OUTPUT TRUNCATED], say so and do
  not guess at the missing part."""


@dataclass
class GateOutput:
    gate_name: str
    content: str
    challenged_claims: List[Dict[str, str]] = field(default_factory=list)
    citations: List[KnowledgeEntry] = field(default_factory=list)
    retrieved: List[KnowledgeEntry] = field(default_factory=list)
    flags: List[str] = field(default_factory=list)
    metadata: Dict[str, str] = field(default_factory=dict)


class _Gate:
    """Shared plumbing: optional source grounding and citation tracking."""

    name = "gate"
    SYSTEM_PROMPT = ""
    USER_PROMPT_TEMPLATE = ""
    PINNED_IDS: List[str] = []

    def __init__(self, llm_client: LLMClient, retriever=None, allowed_traditions=None):
        self.llm_client = llm_client
        self.retriever = retriever
        self.allowed_traditions = set(allowed_traditions) if allowed_traditions is not None else None

    def _grounding_entries(self) -> List[KnowledgeEntry]:
        if self.retriever is None:
            return []
        entries = [self.retriever.by_id(i) for i in self.PINNED_IDS]
        return [
            e for e in entries
            if e is not None and (self.allowed_traditions is None or e.tradition in self.allowed_traditions)
        ]

    def _call(self, **fields) -> GateOutput:
        entries = self._grounding_entries()
        grounding = (
            GroundedDimension._format_grounding(entries)
            if entries else "(no reference material for this step under the current tradition selection)"
        )
        user_prompt = self.USER_PROMPT_TEMPLATE.format(grounding=grounding, **fields)
        content = self.llm_client.complete(framed(self.SYSTEM_PROMPT + "\n\n" + GATE_OUTPUT_RULES), user_prompt)
        cited = GroundedDimension._cited(content, entries)
        flags = []
        if self.retriever is not None and len(entries) < len(self.PINNED_IDS):
            flags.append(f"{self.name}: {len(self.PINNED_IDS) - len(entries)} method source(s) left out by the tradition selection")
        return GateOutput(gate_name=self.name, content=content, citations=cited, retrieved=entries, flags=flags)


def _dimension_block(dimension_outputs: List[DimensionOutput]) -> str:
    return "\n\n".join(
        f"-- {d.dimension} --\n{d.analysis}" for d in dimension_outputs
    ) or "(no dimension analyses available)"


class Gate1FirstKindRecognition(_Gate):
    """Spinoza's "first kind of knowledge": opinion or imagination, formed
    from hearsay and casual experience without examination. This gate does
    NOT validate anything. It states the decision and the decision-maker's
    initial framing plainly, as a provisional starting point, so later
    gates have something explicit to test."""

    name = "gate1_first_kind_recognition"
    PINNED_IDS = ["spinoza-e2p40s2-three-kinds-of-knowledge"]

    SYSTEM_PROMPT = """You write the Decision Framing section of a decision-support memorandum.
Your job is to state clearly what decision is being faced and how it is
currently being framed, before anyone evaluates it. Do not validate,
correct or defend the framing yet. Treat what you describe as a
provisional starting point, the kind of belief that rests on report and
first impressions rather than examination."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Reference material on the method (use only if it helps the reader):
{grounding}

Write the Decision Framing. Cover, in this order:
1. The decision: who must decide what, by when, and under what stated
   constraints. If the case does not say, write that it does not say.
2. The framing: how the decision-maker or the case presents the choice,
   including what is presented as the only options.
3. Any preference the decision-maker already seems to have.
4. Assumptions the case states as fact that have not been examined. For
   each, say whether the case states it outright or only implies it.
Do not evaluate any of this yet."""

    def run(self, scenario: str) -> GateOutput:
        return self._call(scenario=scenario.strip())


class Gate2SecondKindGrounding(_Gate):
    """Spinoza's "second kind of knowledge": reason, understanding through
    general properties rather than fragments. This gate reasons across the
    dimension analyses and states where they agree, where they conflict,
    and what each main course of action gains and gives up."""

    name = "gate2_second_kind_grounding"
    PINNED_IDS = ["spinoza-e2p40s2-three-kinds-of-knowledge"]

    SYSTEM_PROMPT = """You write the Tensions and Tradeoffs section of a decision-support
memorandum. You are given separate analyses of one decision (evidence,
alternatives, stakeholders, character, moral counsel, bias, analytics).
Reason across them: show where they reinforce each other, where they pull
in different directions, and what each main course of action gains and
gives up. Use only what the analyses and the case support."""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

Analyses of this decision:
{dimension_analyses}

Reference material on the method (use only if it helps the reader):
{grounding}

Write the Tensions and Tradeoffs. Cover:
1. Points on which several analyses agree, naming which ones.
2. Real tensions: where one analysis points one way and another points a
   different way. Name the analyses and state the tension in one sentence
   each. Do not smooth over a tension that is real.
3. For the two or three main courses of action, what each gains and what it
   gives up.
4. What remains uncertain even after reasoning across the analyses, and
   which single unknown matters most to the choice.
Do not introduce claims the analyses or the case do not support."""

    def run(self, scenario: str, dimension_outputs: List[DimensionOutput]) -> GateOutput:
        return self._call(scenario=scenario.strip(), dimension_analyses=_dimension_block(dimension_outputs))


CLAIMS_HEADER = "CHALLENGED CLAIMS:"
_CLAIM_LINE_RE = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*(.+?)\s*$")


def parse_challenged_claims(text: str) -> List[Dict[str, str]]:
    """Parse the fixed-format list Gate 3 must end with.

    Each line looks like:
      - <claim> | wrong if: <condition> | would settle it: <evidence>
    Lines that do not have all three parts are kept with empty fields, so a
    malformed answer is visible rather than silently dropped.
    """
    idx = text.upper().rfind(CLAIMS_HEADER)
    if idx < 0:
        return []
    claims = []
    for line in text[idx + len(CLAIMS_HEADER):].splitlines():
        m = _CLAIM_LINE_RE.match(line)
        if not m:
            if claims and line.strip() == "":
                continue
            if claims:
                break
            continue
        parts = [p.strip() for p in m.group(1).split("|")]
        claim = {"claim": parts[0], "wrong_if": "", "would_settle_it": ""}
        for p in parts[1:]:
            low = p.lower()
            if low.startswith("wrong if"):
                claim["wrong_if"] = p.split(":", 1)[-1].strip()
            elif low.startswith("would settle it") or low.startswith("settled by"):
                claim["would_settle_it"] = p.split(":", 1)[-1].strip()
        claims.append(claim)
    return claims


class Gate3PopperianChallenge(_Gate):
    """Popperian challenge, from outside Spinoza's framework entirely. This
    gate argues the strongest case against the reasoned synthesis and lists
    the claims it tests in a fixed format that is parsed and stored."""

    name = "gate3_popperian_challenge"
    PINNED_IDS = [
        "popper-1963-falsifiability-criterion",
        "popper-1963-risky-predictions",
        "popper-1963-ad-hoc-rescue",
    ]

    SYSTEM_PROMPT = f"""You write the Strongest Dissenting Case section of a decision-support
memorandum. Your job is to argue, as a capable advocate for a different
course would, against the direction the reasoned synthesis points. Try to
show how the reasoning could be wrong; do not confirm it and do not soften
the case into general hedging. Apply a falsification test to the decision:
for each claim the advice rests on, ask what observation would show it to
be false, whether the supporting evidence is evidence one would have seen
anyway, and whether a contrary fact is being explained away. This adapts
Popper's test for scientific theories to a practical decision.

End your answer with the line {CLAIMS_HEADER} followed by two to five lines,
each in exactly this form:
- <claim being challenged> | wrong if: <what would make it false> | would settle it: <evidence that would decide it>"""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

The initial framing:
{gate1}

The reasoned synthesis (tensions and tradeoffs):
{gate2}

Reference material on the method:
{grounding}

Write the strongest dissenting case. Name the specific claims from the
initial framing or the reasoned synthesis that you are challenging, state
the strongest plausible way each could be wrong, and say what evidence
would settle it. Then end with the claims list in the required format."""

    def run(self, scenario: str, gate1: GateOutput, gate2: GateOutput) -> GateOutput:
        out = self._call(scenario=scenario.strip(), gate1=gate1.content, gate2=gate2.content)
        out.challenged_claims = parse_challenged_claims(out.content)
        if not out.challenged_claims:
            out.flags.append(f"{self.name}: no challenged-claims list found in the dissenting case")
        return out


# Tolerate Markdown emphasis around labels ("**Confidence:** moderate").
_CONFIDENCE_RE = re.compile(r"confidence[*_\s]*:[*_\s]*(low|moderate|medium|high)", re.IGNORECASE)
_CHANGED_RE = re.compile(r"effect of the dissenting case[*_\s]*:[*_\s]*(.{0,200})", re.IGNORECASE)


def parse_lean(text: str) -> Dict[str, str]:
    meta = {}
    m = _CONFIDENCE_RE.search(text)
    if m:
        level = m.group(1).lower()
        meta["confidence"] = "moderate" if level == "medium" else level
    m = _CHANGED_RE.search(text)
    if m:
        first = m.group(1).strip().split("\n")[0]
        meta["dissent_effect"] = first
        level = re.match(r"(?i)\s*(reversed|revised|refined|unchanged)\b", first)
        if level:
            meta["dissent_effect_level"] = level.group(1).lower()
        meta["dissent_changed_lean"] = (
            "no" if re.match(r"(?i)\s*(no|none|it did not|did not|unchanged|refined)\b", first) else "yes")
    return meta


class Gate4ThirdKindJudgment(_Gate):
    """Spinoza's "third kind of knowledge" (scientia intuitiva), used here as
    the name for the closing, integrated judgment, in the register of
    practical wisdom. It must state a confidence level, what would change
    the lean, and whether the dissenting case changed it."""

    name = "gate4_third_kind_judgment"
    PINNED_IDS = [
        "spinoza-e5p25-third-kind-highest-virtue",
        "aristotle-ne-vi5-phronesis-definition",
    ]

    SYSTEM_PROMPT = """You write the Advisory Lean section of a decision-support memorandum.
You advise; the human decision-maker decides and is accountable. Form one
integrated judgment that accounts for the reasoned synthesis AND the
dissenting case, in the voice of practical wisdom rather than a summary of
earlier sections. Phrase it as advice ("the advisor leans toward..."),
never as an instruction or a decision. Do not say the decision-maker must
or has to do anything.

Begin with these four labeled lines, then explain your reasoning:
Lean: <one or two sentences>
Confidence: <low, moderate or high> - <the main reason>
What would change this lean: <two or three specific facts or events>
Effect of the dissenting case: <one word, reversed, revised, refined or unchanged> - <how>
  (reversed: the lean now points the other way; revised: the recommended
  course changed; refined: same course, but its form, conditions or
  confidence changed; unchanged: no change)"""

    USER_PROMPT_TEMPLATE = """Decision scenario:
{scenario}

The initial framing:
{gate1}

The reasoned synthesis (tensions and tradeoffs):
{gate2}

The dissenting case:
{gate3}

Reference material on the method (use only if it helps the reader):
{grounding}

Form the advisory lean, starting with the four labeled lines."""

    def run(self, scenario: str, gate2: GateOutput, gate3: GateOutput, gate1: Optional[GateOutput] = None) -> GateOutput:
        out = self._call(
            scenario=scenario.strip(),
            gate1=gate1.content if gate1 is not None else "(not provided)",
            gate2=gate2.content,
            gate3=gate3.content,
        )
        out.metadata = parse_lean(out.content)
        if "confidence" not in out.metadata:
            out.flags.append(f"{self.name}: advisory lean did not state a confidence level")
        return out


ALL_GATE_CLASSES = [
    Gate1FirstKindRecognition,
    Gate2SecondKindGrounding,
    Gate3PopperianChallenge,
    Gate4ThirdKindJudgment,
]
