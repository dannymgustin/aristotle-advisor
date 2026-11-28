"""Shared schema for every knowledge-base entry.

Design note (2026-11-06 rebuild): the October version of this knowledge base
defaulted every entry to `verified_by_human: false` because entries were
drafted from training-time familiarity with canonical texts, not checked
against a real edition. This rebuild replaces that single boolean with a
`verification_status` field that tells the truth about *how* an entry was
grounded, so "verified" never again means "Claude was confident about it":

- FETCHED_FROM_PRIMARY_SOURCE: the `text` was pulled from a live fetch of a
  public-domain primary source (a specific translation, at a specific URL)
  during this build, and the locator below points at exactly where in that
  source it came from. This is strong grounding, but it is still not the
  same as a human reading and signing off on it -- see HUMAN_VERIFIED.
- HUMAN_VERIFIED: a human (Daniel, or another named reviewer) has personally
  checked this entry against the cited edition. Nothing in this rebuild
  carries this status yet; it is here so the loader has somewhere to go
  once a real verification pass happens.
- PARAPHRASE_WITH_CITATION: the entry paraphrases a copyrighted modern
  source (e.g. Kahneman, Simon, Argyris, Schon) rather than quoting it, and
  cites where the idea comes from. Paraphrase is the correct content_type
  for these regardless of verification_status.
- PARAPHRASE_CHECKED_AGAINST_SOURCE: a paraphrase that was compared against
  the full text of the source during the build (by the assistant, working
  from a copy of the paper supplied through the NYU library), with page
  numbers recorded in the locator. Stronger than PARAPHRASE_WITH_CITATION,
  which only means the citation details were checked. Still not the same
  as HUMAN_VERIFIED.
- UNVERIFIED_PLACEHOLDER: drafted from general familiarity with the source,
  not yet checked against any specific edition. Must not be treated as
  citable until it is re-graded.

The loader (loader.py) enforces the invariants that make these flags mean
something: a `quotation` must have a `locator` and a `source_url`, and
content type / verification status are validated against the enums below
rather than accepted as free text.
"""
from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

# The eight judgment dimensions from the Aristotle Project spec. Entry tags
# are validated against this fixed vocabulary so a typo in a YAML file fails
# fast instead of silently producing an unretrievable entry.
DIMENSION_VOCAB = {
    "evidence",
    "alternatives",
    "stakeholders",
    "virtues_character",
    "moral_wisdom_counsel",
    "bias_audit",
    "ai_analytics_audit",
    "reflection_learning",
}

TRADITION_VOCAB = {
    "aristotelian",
    "stoic",
    "spinoza",
    "confucian",
    "gita",
    "behavioral",
    "ai_research",
    "kantian",
    "utilitarian",
    "critical_rationalism",
    "professional_standards",
    "practical_method",
    "smith",
}


class ContentType(str, Enum):
    QUOTATION = "quotation"
    PARAPHRASE = "paraphrase"
    INTERPRETATION = "interpretation"
    SYSTEM_INFERENCE = "system_inference"


class VerificationStatus(str, Enum):
    FETCHED_FROM_PRIMARY_SOURCE = "fetched_from_primary_source"
    HUMAN_VERIFIED = "human_verified"
    PARAPHRASE_WITH_CITATION = "paraphrase_with_citation"
    PARAPHRASE_CHECKED_AGAINST_SOURCE = "paraphrase_checked_against_source"
    UNVERIFIED_PLACEHOLDER = "unverified_placeholder"


class KnowledgeEntry(BaseModel):
    id: str = Field(..., description="Unique slug, e.g. 'spinoza-e2p40s2-three-kinds-of-knowledge'.")
    tradition: str
    dimension_tags: List[str] = Field(default_factory=list)
    content_type: ContentType
    verification_status: VerificationStatus
    text: str = Field(..., description="The quotation, paraphrase, or interpretive note itself.")
    locator: Optional[str] = Field(
        None, description="Where in the source this comes from, e.g. 'Ethics, Part II, Prop. 40, Schol. 2'."
    )
    source_title: str
    translator_or_edition: Optional[str] = None
    source_url: Optional[str] = None
    notes: Optional[str] = Field(
        None, description="Anything a retriever/human should know: ambiguity, caveats, why this was chosen."
    )

    @field_validator("tradition")
    @classmethod
    def tradition_in_vocab(cls, v: str) -> str:
        if v not in TRADITION_VOCAB:
            raise ValueError(f"tradition '{v}' not in fixed vocabulary {sorted(TRADITION_VOCAB)}")
        return v

    @field_validator("dimension_tags")
    @classmethod
    def tags_in_vocab(cls, v: List[str]) -> List[str]:
        bad = [t for t in v if t not in DIMENSION_VOCAB]
        if bad:
            raise ValueError(f"dimension_tags {bad} not in fixed vocabulary {sorted(DIMENSION_VOCAB)}")
        return v

    def model_post_init(self, __context) -> None:
        if self.content_type == ContentType.QUOTATION:
            if not self.locator or not self.source_url:
                raise ValueError(
                    f"entry '{self.id}' is a quotation but is missing a locator and/or source_url; "
                    "quotations must be pinpoint-citable."
                )
        if self.verification_status == VerificationStatus.PARAPHRASE_CHECKED_AGAINST_SOURCE:
            if self.content_type != ContentType.PARAPHRASE or not self.locator or not self.source_url:
                raise ValueError(
                    f"entry '{self.id}' is marked as checked against its source, so it must be "
                    "a paraphrase with page numbers in the locator and a source_url."
                )
