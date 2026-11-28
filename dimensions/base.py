"""Common interface every judgment dimension module implements.

A "dimension" is one lens the Advisor applies to a decision scenario (e.g.
Evidence, Stakeholders, Bias Audit). Each dimension:

1. Receives the decision scenario as plain text.
2. Pulls relevant grounding from the knowledge base via a KnowledgeRetriever.
3. Asks an LLMClient to analyze the scenario through this dimension's lens,
   using the retrieved grounding as context rather than the model's own
   unsupported assertions about e.g. what Aristotle said.
4. Returns a DimensionOutput.

Citation honesty (added after the first live run, 2026-11-11): the first
real memorandum listed every RETRIEVED entry under "Citations", including
two Meditations passages the analysis never used, while the analysis leaned
on Tversky & Kahneman, which had not been retrieved at all. That is the
"citation correctness is not citation faithfulness" problem the Literature
Survey warns about (Wallat et al., 2024). The fix here has three parts:

- The model is told to mark each use of a reference with its bracketed
  entry id, e.g. [simon-1955-bounded-rationality].
- DimensionOutput separates `citations` (entries whose id actually appears
  in the analysis) from `retrieved` (everything that was offered).
- A dimension can pin the entries its own prompt names (PINNED_IDS), so a
  prompt never asks for "the Kahneman/Lovallo/Sibony checklist" without
  that entry being in front of the model.

This checks that a cited entry was offered and was referenced. It does NOT
check that the analysis represents the entry faithfully; that still needs a
human reader or a separate faithfulness test.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional

from advisor.framing import framed
from advisor.llm_client import LLMClient
from knowledge_base.retriever import KnowledgeRetriever
from knowledge_base.schema import KnowledgeEntry

OUTPUT_RULES = """Output rules:
- Plain text only. No Markdown symbols such as # headings or ** bold.
- Aim for 300 to 450 words. Finish your last sentence.
- Do not open with a summary or list of the case facts; the reader has the
  case, and every other section would repeat it. Refer to a fact only where
  you use it.
- Whenever you rely on an item from the reference material, put its
  bracketed id right after the sentence, exactly as given, for example
  [simon-1955-bounded-rationality]. Only cite ids that appear in the
  reference material below, and only when you actually used that item.
- If none of the reference material is relevant, say so and cite nothing.
- Cite a source only for what its words actually say, and only where it
  does work in your argument: a point that would stand just as well
  without it should not carry the citation. If you apply a source beyond
  what it says, write "applied here by extension" and keep the extension
  modest.
- Keep three things distinct: facts the case states, points from the
  reference material, and your own inferences. Write inferences as
  inferences (for example "this suggests"). Do not invent figures, names,
  dates or events the case does not give; if a figure you need is missing,
  say that it is missing.
- Put words in quotation marks only if they are copied exactly from the
  case or the reference material, and copy them exactly. Do not use
  quotation marks for your own phrases, for a hypothetical statement or
  maxim, or for a summary of another analysis; write those without
  quotation marks."""


def citation_line(entry: KnowledgeEntry) -> str:
    """Short human-readable citation, e.g. 'Meditations, Book II, Section 5'.

    Avoids repeating the work's name when the locator starts with it
    ("The Analects of Confucius, Analects, Book IV" becomes "The Analects of
    Confucius, Book IV")."""
    if not entry.locator:
        return entry.source_title
    title, loc = entry.source_title, entry.locator
    if loc.lower().startswith(title.lower()):
        return loc
    first, _, rest = loc.partition(", ")
    norm = lambda x: re.sub(r"[^a-z]", "", x.lower())
    if rest and not re.search(r"\d", first) and len(norm(first)) >= 5 and norm(first) in norm(title):
        loc = rest
    return f"{title}, {loc}"


@dataclass
class DimensionOutput:
    dimension: str
    analysis: str
    citations: List[KnowledgeEntry] = field(default_factory=list)
    retrieved: List[KnowledgeEntry] = field(default_factory=list)
    flags: List[str] = field(default_factory=list)
    confidence_note: Optional[str] = None

    def citation_summary(self) -> List[str]:
        """Entries the analysis actually referenced by id."""
        return [f"{citation_line(c)} [{c.id}]" for c in self.citations]

    def uncited_summary(self) -> List[str]:
        """Entries that were offered to the model but not referenced."""
        cited_ids = {c.id for c in self.citations}
        return [f"{citation_line(r)} [{r.id}]" for r in self.retrieved if r.id not in cited_ids]


class Dimension(ABC):
    """Abstract base class every dimension module subclasses."""

    name: str = "base"

    def __init__(self, retriever: KnowledgeRetriever, llm_client: LLMClient, allowed_traditions=None):
        """allowed_traditions: optional set of tradition names. When given,
        only knowledge-base entries from those traditions are offered to the
        model (this is how tradition selection and secular-only mode work)."""
        self.retriever = retriever
        self.llm_client = llm_client
        self.allowed_traditions = set(allowed_traditions) if allowed_traditions is not None else None

    @abstractmethod
    def analyze(self, scenario: str) -> DimensionOutput:
        """Run this dimension's analysis over the decision scenario."""
        raise NotImplementedError


class GroundedDimension(Dimension):
    """A dimension that follows the standard retrieve -> prompt -> cite flow.

    Subclasses supply the prompts and settings; the flow itself lives here
    so every dimension handles grounding and citation the same way.
    """

    SYSTEM_PROMPT: str = ""
    USER_PROMPT_TEMPLATE: str = ""  # must contain {scenario} and {grounding}
    CONFIDENCE_NOTE: Optional[str] = None
    PINNED_IDS: List[str] = []
    TOP_K: int = 4
    # Optional cap on entries from any one tradition (pins included), so a
    # dimension that is meant to be pluralistic is not filled by one pack
    # that happens to share words with the case.
    MAX_PER_TRADITION: Optional[int] = None

    def _retrieve(self, scenario: str) -> List[KnowledgeEntry]:
        """Pinned entries first, then the best lexical matches, then any other
        entries tagged for this dimension, up to TOP_K beyond the pinned ones.

        The fill step exists because the knowledge base is small and a short
        scenario often shares few words with a classical passage, so lexical
        ranking alone returns too little. Once the knowledge base grows, the
        fill step should be dropped so ranking decides what is offered.
        """
        allowed = self.allowed_traditions
        permitted = lambda e: allowed is None or e.tradition in allowed
        pinned = [e for e in (self.retriever.by_id(i) for i in self.PINNED_IDS) if e is not None and permitted(e)]
        ranked = self.retriever.search(scenario, dimension_tag=self.name, top_k=len(self.retriever.entries))
        chosen = list(pinned)
        seen = {e.id for e in chosen}
        per_trad = {}
        for e in chosen:
            per_trad[e.tradition] = per_trad.get(e.tradition, 0) + 1
        for e in [x for x in ranked + self.retriever.by_dimension(self.name) if permitted(x)]:
            if len(chosen) >= len(pinned) + self.TOP_K:
                break
            if e.id in seen:
                continue
            if self.MAX_PER_TRADITION is not None and per_trad.get(e.tradition, 0) >= self.MAX_PER_TRADITION:
                continue
            chosen.append(e)
            seen.add(e.id)
            per_trad[e.tradition] = per_trad.get(e.tradition, 0) + 1
        return chosen

    @staticmethod
    def _format_grounding(entries: List[KnowledgeEntry]) -> str:
        if not entries:
            return "(no reference material was retrieved for this scenario)"
        from knowledge_base.traditions import TRADITION_LABELS
        return "\n\n".join(
            f"[{e.id}] ({TRADITION_LABELS.get(e.tradition, e.tradition)}; {e.content_type.value}; "
            f"{e.verification_status.value}; {citation_line(e)})\n{e.text.strip()}"
            for e in entries
        )

    @staticmethod
    def _cited(analysis: str, entries: List[KnowledgeEntry]) -> List[KnowledgeEntry]:
        mentioned = set(re.findall(r"\[([a-z0-9][a-z0-9\-]+)\]", analysis))
        return [e for e in entries if e.id in mentioned]

    @staticmethod
    def _unknown_ids(analysis: str, entries: List[KnowledgeEntry]) -> List[str]:
        """Bracketed ids in the analysis that were never offered: either an
        invented citation or a source the model remembered rather than read."""
        offered = {e.id for e in entries}
        mentioned = re.findall(r"\[([a-z][a-z0-9]*(?:-[a-z0-9]+){2,})\]", analysis)
        return sorted({m for m in mentioned if m not in offered})

    def analyze(self, scenario: str) -> DimensionOutput:
        retrieved = self._retrieve(scenario)
        user_prompt = self.USER_PROMPT_TEMPLATE.format(
            scenario=scenario.strip(), grounding=self._format_grounding(retrieved)
        )
        analysis = self.llm_client.complete(framed(self.SYSTEM_PROMPT + "\n\n" + OUTPUT_RULES), user_prompt)
        cited = self._cited(analysis, retrieved)

        flags = []
        if self.allowed_traditions is not None:
            excluded = [
                i for i in self.PINNED_IDS
                if (e := self.retriever.by_id(i)) is not None and e.tradition not in self.allowed_traditions
            ]
            if excluded:
                flags.append(
                    f"{self.name}: {len(excluded)} core source(s) left out by the tradition selection"
                )
        if not retrieved:
            flags.append(f"{self.name}: no reference material retrieved")
        elif not cited:
            flags.append(f"{self.name}: analysis cited none of the reference material offered")
        unknown = self._unknown_ids(analysis, retrieved)
        if unknown:
            flags.append(f"{self.name}: cited id(s) that were not offered: {', '.join(unknown)}")

        return DimensionOutput(
            dimension=self.name,
            analysis=analysis,
            citations=cited,
            retrieved=retrieved,
            flags=flags,
            confidence_note=self.CONFIDENCE_NOTE,
        )


class DimensionStub(Dimension):
    """Placeholder for a dimension not yet implemented in this phase.

    Raising NotImplementedError (rather than silently returning an empty
    DimensionOutput) is deliberate: a memorandum that quietly dropped a
    dimension would misrepresent itself as covering all eight.
    """

    def analyze(self, scenario: str) -> DimensionOutput:
        raise NotImplementedError(
            f"Dimension '{self.name}' is a Phase 1 stub and is not yet "
            "implemented. See docs/BUILD_PLAN.md for the Phase 2 plan."
        )
