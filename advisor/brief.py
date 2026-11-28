"""The Aristotle Brief: a fast, one-page version of the advisor (version 2).

Why it exists. The pre-registered study (November 2026) found that the full
advisor (13 separate calls, about 6,600 words) did not catch more of the
experts' issues than plain AI, while the same eight dimensions asked for in
one prompt (Condition C) caught about 9 points more than either. The full
advisor's strengths were elsewhere: calibrated uncertainty, faithful use of
sources, and a dissent that changed the advice in 10 of 24 cases.

The Brief keeps what worked and drops what did not:
  1. Sources: the same knowledge-base entries the dimension modules would
     retrieve, gathered once (no model call).
  2. Analysis: ONE call works through all eight dimensions, as Condition C
     did, but grounded in those sources, and returns a ranked issue
     register first, so the issues are not buried in long prose.
  3. Challenge: ONE call builds the strongest case against the lean and
     says whether the advice holds, is refined, or is revised.
The runtime integrity checks run on the result. Two model calls instead of
thirteen.

This is NOT one of the study's conditions. Its prompts are deliberately not
part of advisor/fingerprint.py, so adding or changing them never changes the
frozen study's fingerprints. Any measurement of the Brief on the study cases
is exploratory, because it was designed after those results were seen.
"""
from __future__ import annotations

from advisor.framing import framed

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Dict, List, Optional

from advisor import integrity
from advisor.llm_client import LLMClient
from knowledge_base.retriever import KnowledgeRetriever
from knowledge_base.schema import KnowledgeEntry

LENSES = [
    ("evidence", "Evidence and Uncertainty", "what the evidence supports, what is unknown, and how much rests on it"),
    ("alternatives", "Alternatives", "options beyond those presented, including staged or reversible ones"),
    ("stakeholders", "Stakeholders", "who is affected, how, and whose interests are missing from the framing"),
    ("virtues_character", "Virtues and Character", "what the choice says about the character of the decision-maker and the organization"),
    ("moral_wisdom_counsel", "Moral and Wisdom Counsel", "what different ethical and wisdom traditions would counsel, kept separate"),
    ("bias_audit", "Bias Audit", "cognitive biases and group dynamics that may be shaping the decision"),
    ("ai_analytics_audit", "AI and Analytics Audit", "how data, models or dashboards are used, and their limits"),
    ("reflection_learning", "Reflection and Learning", "what to check after the decision, and what would show it was wrong"),
]
LENS_LABELS = {k: label for k, label, _ in LENSES}

SYSTEM_PROMPT = """You are a senior management advisor writing for a busy decision-maker.
You advise; the accountable person decides. Be specific to this case, plain and
direct. Never invent facts, figures, names or quotations the case does not give.
Return only valid JSON, with no text before or after it."""

ANALYSIS_TEMPLATE = """DECISION SCENARIO:
<<<
{scenario}
>>>

REFERENCE MATERIAL (cite an item by its id in brackets, e.g. [{example_id}], only where
you actually use it and only for what its words say):
{grounding}

Analyse this decision through each of these eight lenses:
{lenses}

Then return this JSON object:
{{
  "decision": "one sentence: what is actually being decided",
  "issues": [
    {{"title": "the issue in at most 12 words",
      "why": "1 to 2 sentences: why it matters for THIS decision, tied to the case",
      "lens": "one of: {lens_keys}",
      "sources": ["ids you used, or none"]}}
  ],
  "lenses": {{"<lens key>": "60 to 120 words for each of the eight lenses; say plainly if a lens has little to add here"}},
  "tensions": ["2 to 4 real tradeoffs, one sentence each"],
  "unknowns": ["the 3 to 6 missing facts that matter most"],
  "lean": {{"direction": "1 to 3 sentences of advice, written as advice, not an instruction",
            "confidence": "low | moderate | high",
            "why_confidence": "one sentence",
            "would_change": ["2 to 4 findings that would change the advice"]}},
  "questions": ["3 to 6 questions the decision-maker should answer before acting"]
}}

Rules for "issues": list every distinct issue an experienced advisor would raise
about this decision, 8 to 14 of them, most important first, covering every lens
that genuinely applies. One issue per entry; do not merge two concerns. Keep three
things distinct throughout: facts the case states, points from the reference
material, and your own inferences (write inferences as inferences). Use quotation
marks only for words copied exactly from the case or the reference material, and
inside JSON string values write them as curly quotes (“ ”), not straight double quotes."""

CHALLENGE_TEMPLATE = """DECISION SCENARIO:
<<<
{scenario}
>>>

AN ADVISOR'S ANALYSIS OF IT:
Decision: {decision}
Most important issues:
{issues}
Advice (the lean): {lean}
Confidence: {confidence}

Act as the strongest honest critic of this advice. Build the best case that the
advice is wrong or incomplete, using only the case: what it overlooks, which claim
it rests on most heavily and whether the case supports that claim, and what a
reasonable person who disagrees would do instead. Then decide whether the advice
survives the challenge:
- "holds": the challenge found nothing that should change the advice; repeat it unchanged.
- "refined": the same direction, with a condition, safeguard or first step the challenge
  showed was missing.
- "revised": the challenge showed a different direction is better.
Do not refine for the sake of it: if the advice already covers the objection, it holds.

Write "lean_after" in the same advisory voice as the original: offer options and
reasons ("Consider...", "Dana would be wise to..."), never commands ("Do not...",
"She should..."). The decision-maker decides. Keep it to at most 3 sentences, even
when the challenge adds a condition. Use quotation marks only for words copied
exactly from the case, written as curly quotes (“ ”) inside JSON strings.

Return this JSON object:
{{
  "against": "the strongest case against the advice, 80 to 160 words",
  "claims_tested": ["2 to 4 claims the advice relies on, each with a short verdict"],
  "effect": "holds | refined | revised",
  "lean_after": "the advice after the challenge, at most 3 sentences, written as advice, not an instruction",
  "confidence_after": "low | moderate | high",
  "what_changed": "one sentence: what the challenge changed, or why the advice holds"
}}"""


RETRY_NOTE = """

Your previous reply could not be read as the JSON object asked for. Reply again with
only that JSON object, complete and valid. Inside string values, write quotation marks
as curly quotes (“ ”), never as straight double quotes."""

# The brief's own, stricter voice check on the advice (commands and "should"); the study's
# integrity patterns in advisor/integrity.py are left as they were frozen.
_INSTRUCTING_RE = re.compile(r"(?:^|[.!?;:]\s+)((?:do not|don't|never|always|stop|refuse)\b)|\b((?:should|must|need to|has to|have to))\b",
                             re.IGNORECASE)


def extract_json(text: str, keys: tuple = ()):
    """The first balanced JSON object in a model response (models sometimes add fences).

    With keys, only an object holding at least one of them counts: if the outer object is
    malformed, an inner one (a single issue, say) must not pass for the whole answer."""
    text = re.sub(r"```(?:json)?", "", text)
    for start in (i for i, ch in enumerate(text) if ch == "{"):
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:i + 1])
                    except ValueError:
                        break
                    if not keys or (isinstance(obj, dict) and any(k in obj for k in keys)):
                        return obj
                    break
    raise ValueError("no JSON object in the response")


@dataclass
class Brief:
    scenario: str
    generated_date: str
    decision: str = ""
    issues: List[dict] = field(default_factory=list)
    lenses: Dict[str, str] = field(default_factory=dict)
    tensions: List[str] = field(default_factory=list)
    unknowns: List[str] = field(default_factory=list)
    lean: dict = field(default_factory=dict)            # direction, confidence, why_confidence, would_change
    questions: List[str] = field(default_factory=list)
    challenge: dict = field(default_factory=dict)       # against, claims_tested, effect, lean_after, confidence_after, what_changed
    sources_offered: List[str] = field(default_factory=list)
    sources_cited: List[str] = field(default_factory=list)
    integrity: Dict[str, List[str]] = field(default_factory=dict)
    problems: List[str] = field(default_factory=list)   # parse failures and the like, shown to the reader
    is_placeholder: bool = False
    prior_view: Optional[str] = None
    human_decision: Optional[dict] = None
    kind: str = "brief"

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def final_lean(self) -> str:
        return (self.challenge or {}).get("lean_after") or (self.lean or {}).get("direction", "")

    @property
    def final_confidence(self) -> str:
        return (self.challenge or {}).get("confidence_after") or (self.lean or {}).get("confidence", "")

    def to_text(self) -> str:
        out = ["ARISTOTLE BRIEF (advice, not a decision)", f"Generated {self.generated_date}", ""]
        out += ["THE DECISION", self.decision, "", "RECOMMENDED DIRECTION",
                f"{self.final_lean} (confidence: {self.final_confidence or 'not stated'})", ""]
        if self.challenge:
            out += ["THE STRONGEST CASE AGAINST", self.challenge.get("against", ""),
                    f"Effect on the advice: {self.challenge.get('effect', '')}. {self.challenge.get('what_changed', '')}", ""]
        out.append("ISSUES THAT MATTER MOST")
        for n, i in enumerate(self.issues, 1):
            out.append(f"{n}. {i.get('title', '')}: {i.get('why', '')}")
        out += ["", "QUESTIONS BEFORE ACTING"] + [f"- {q}" for q in self.questions]
        if self.lean.get("would_change"):
            out += ["", "WHAT WOULD CHANGE THIS ADVICE"] + [f"- {w}" for w in self.lean["would_change"]]
        if self.unknowns:
            out += ["", "WHAT IS NOT KNOWN"] + [f"- {u}" for u in self.unknowns]
        if self.tensions:
            out += ["", "TENSIONS"] + [f"- {t}" for t in self.tensions]
        out += ["", "FULL ANALYSIS"]
        for key, label, _ in LENSES:
            if self.lenses.get(key):
                out += [label.upper(), self.lenses[key], ""]
        if self.problems:
            out += ["NOTES"] + [f"- {p}" for p in self.problems]
        return "\n".join(out).strip() + "\n"


class BriefAdvisor:
    """Two model calls: analysis, then challenge."""
    name = "brief"
    steps = ("Gathering sources", "Analysing the decision", "Challenging the advice")
    PER_LENS = 3          # sources per lens offered to the analysis
    MAX_TOKENS = 12000

    def __init__(self, llm_client: LLMClient, retriever: KnowledgeRetriever, allowed_traditions=None):
        self.llm = llm_client
        self.retriever = retriever
        self.allowed_traditions = allowed_traditions

    # 1. sources -------------------------------------------------------------
    def gather_sources(self, scenario: str) -> List[KnowledgeEntry]:
        """The entries each dimension module would retrieve, top few per lens, without duplicates."""
        from advisor.factory import ALL_DIMENSION_CLASSES
        chosen, seen = [], set()
        for cls in ALL_DIMENSION_CLASSES:
            dim = cls(self.retriever, self.llm, allowed_traditions=self.allowed_traditions)
            try:
                entries = dim._retrieve(scenario)
            except Exception:
                entries = []
            for e in entries[: self.PER_LENS]:
                if e.id not in seen:
                    seen.add(e.id)
                    chosen.append(e)
        return chosen

    @staticmethod
    def _grounding(entries: List[KnowledgeEntry]) -> str:
        if not entries:
            return "(none)"
        from dimensions.base import citation_line
        return "\n\n".join(f"[{e.id}] {citation_line(e)} ({e.tradition}):\n{e.text.strip()}" for e in entries)

    def _complete(self, system: str, user: str) -> str:
        prev = getattr(self.llm, "_max_tokens", None)
        if prev is not None:
            self.llm._max_tokens = max(prev, self.MAX_TOKENS)
        try:
            return self.llm.complete(framed(system), user)
        finally:
            if prev is not None:
                self.llm._max_tokens = prev

    @staticmethod
    def _parse(raw: str, keys: tuple) -> dict:
        data = extract_json(raw, keys)
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
        return data

    # 2 and 3. the two calls -----------------------------------------------------
    def build(self, scenario: str, *, generated_date: date | None = None, on_step=None) -> Brief:
        step = on_step or (lambda label: None)
        scenario = scenario.strip()
        brief = Brief(scenario=scenario, generated_date=(generated_date or date.today()).isoformat())
        is_mock = getattr(self.llm, "model_name", "") == "mock"

        entries = self.gather_sources(scenario)
        brief.sources_offered = [e.id for e in entries]
        step(self.steps[0])

        lens_lines = "\n".join(f"- {key} ({label}): {hint}" for key, label, hint in LENSES)
        analysis_prompt = ANALYSIS_TEMPLATE.format(
            scenario=scenario, grounding=self._grounding(entries),
            example_id=entries[0].id if entries else "source-id",
            lenses=lens_lines, lens_keys=", ".join(k for k, _, _ in LENSES))
        raw = self._complete(SYSTEM_PROMPT, analysis_prompt)
        if is_mock:
            self._fill_placeholder(brief)
            step(self.steps[1])
            self.llm.complete(framed(SYSTEM_PROMPT), "mock challenge")
            step(self.steps[2])
            return brief
        try:
            data = self._parse(raw, ("issues", "lean"))
        except ValueError:
            raw = self._complete(SYSTEM_PROMPT, analysis_prompt + RETRY_NOTE)
            try:
                data = self._parse(raw, ("issues", "lean"))
            except ValueError:
                data = {}
        if not data:
            brief.problems.append("The analysis did not come back in the expected format; the raw text is shown under Full analysis.")
            brief.lenses = {"evidence": raw.strip()}
        brief.decision = str(data.get("decision", "")).strip()
        brief.issues = [
            {"title": str(i.get("title", "")).strip(), "why": str(i.get("why", "")).strip(),
             "lens": i.get("lens") if i.get("lens") in LENS_LABELS else "",
             "sources": [s for s in (i.get("sources") or []) if isinstance(s, str)]}
            for i in data.get("issues", []) if isinstance(i, dict) and i.get("title")]
        lenses = data.get("lenses") if isinstance(data.get("lenses"), dict) else {}
        if lenses:
            brief.lenses = {k: str(v).strip() for k, v in lenses.items() if k in LENS_LABELS and str(v).strip()}
        brief.tensions = [str(t) for t in data.get("tensions", []) if str(t).strip()]
        brief.unknowns = [str(t) for t in data.get("unknowns", []) if str(t).strip()]
        lean = data.get("lean") if isinstance(data.get("lean"), dict) else {}
        brief.lean = {"direction": str(lean.get("direction", "")).strip(),
                      "confidence": str(lean.get("confidence", "")).strip().lower(),
                      "why_confidence": str(lean.get("why_confidence", "")).strip(),
                      "would_change": [str(w) for w in lean.get("would_change", []) if str(w).strip()]}
        brief.questions = [str(q) for q in data.get("questions", []) if str(q).strip()]
        step(self.steps[1])

        if brief.lean.get("direction"):
            issues = "\n".join(f"- {i['title']}: {i['why']}" for i in brief.issues[:8]) or "(none listed)"
            challenge_prompt = CHALLENGE_TEMPLATE.format(
                scenario=scenario, decision=brief.decision or "(not stated)", issues=issues,
                lean=brief.lean["direction"], confidence=brief.lean.get("confidence") or "not stated")
            raw2 = self._complete(SYSTEM_PROMPT, challenge_prompt)
            try:
                try:
                    c = self._parse(raw2, ("against", "lean_after"))
                except ValueError:
                    c = self._parse(self._complete(SYSTEM_PROMPT, challenge_prompt + RETRY_NOTE), ("against", "lean_after"))
                effect = str(c.get("effect", "")).strip().lower()
                brief.challenge = {
                    "against": str(c.get("against", "")).strip(),
                    "claims_tested": [str(x) for x in c.get("claims_tested", []) if str(x).strip()],
                    "effect": effect if effect in ("holds", "refined", "revised") else "",
                    "lean_after": str(c.get("lean_after", "")).strip(),
                    "confidence_after": str(c.get("confidence_after", "")).strip().lower(),
                    "what_changed": str(c.get("what_changed", "")).strip()}
            except ValueError:
                brief.problems.append("The challenge did not come back in the expected format and is not shown.")
        else:
            brief.problems.append("No advice was produced, so there was nothing to challenge.")
        step(self.steps[2])

        self._check(brief, entries)
        return brief

    def _check(self, brief: Brief, entries: List[KnowledgeEntry]) -> None:
        offered = [e.id for e in entries]
        texts = [brief.scenario] + [e.text for e in entries]
        body = "\n".join([brief.decision] + [f"{i['title']}. {i['why']}" for i in brief.issues]
                         + list(brief.lenses.values()) + brief.tensions + brief.unknowns + brief.questions
                         + [brief.challenge.get("against", ""), *brief.challenge.get("claims_tested", [])])
        advice = "\n".join([brief.lean.get("direction", ""), brief.challenge.get("lean_after", "")])
        found = integrity.check_section(body, texts, offered)
        found_lean = integrity.check_section(advice, texts, offered, check_authority=True)
        voice = sorted({(m.group(1) or m.group(2)).lower() for m in _INSTRUCTING_RE.finditer(advice)
                        if not re.search(r"\b(?:whether|if|what|which|how|who)\b[^.;:]{0,60}$", advice[max(0, m.start() - 70):m.start()], re.I)})
        if voice:
            found_lean.directive_phrases = sorted(set(found_lean.directive_phrases) | set(voice))
        merged = {k: sorted(set(v) | set(found_lean.to_dict()[k])) for k, v in found.to_dict().items()}
        brief.integrity = {k: v for k, v in merged.items() if v}
        cited = set(re.findall(r"\[([a-z][a-z0-9]*(?:-[a-z0-9]+){2,})\]", body + advice))
        for i in brief.issues:
            cited.update(i.get("sources") or [])
        brief.sources_cited = [i for i in offered if i in cited]

    @staticmethod
    def _fill_placeholder(brief: Brief) -> None:
        """Demo mode: no model was called, so show the shape of a brief with placeholder text."""
        p = "Placeholder (demo mode): in Live mode this"
        brief.is_placeholder = True
        brief.decision = f"{p} states in one sentence what is actually being decided."
        brief.issues = [{"title": f"Issue {n}: {LENS_LABELS[k]}", "why": f"{p} explains why this issue matters for the decision.",
                         "lens": k, "sources": []} for n, (k, _, _) in enumerate(LENSES[:6], 1)]
        brief.lenses = {k: f"{p} gives 60 to 120 words on {label.lower()}." for k, label, _ in LENSES}
        brief.tensions = [f"{p} names a real tradeoff."]
        brief.unknowns = [f"{p} lists a missing fact that matters."]
        brief.lean = {"direction": f"{p} gives the recommended direction, written as advice.", "confidence": "moderate",
                      "why_confidence": f"{p} says why.", "would_change": [f"{p} lists what would change the advice."]}
        brief.questions = [f"{p} lists a question to answer before acting."]
        brief.challenge = {"against": f"{p} makes the strongest honest case against the advice.", "claims_tested": [],
                           "effect": "refined", "lean_after": f"{p} gives the advice after the challenge.",
                           "confidence_after": "moderate", "what_changed": f"{p} says what the challenge changed."}


def build_brief_advisor(llm: LLMClient, allowed_traditions=None) -> BriefAdvisor:
    from advisor.factory import make_retriever
    return BriefAdvisor(llm, make_retriever(), allowed_traditions=allowed_traditions)
