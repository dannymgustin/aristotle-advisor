"""Expert Judgment Profiles: the benchmark each output is scored against.

A profile lists the consequential issues the case author's teaching note
treats as important for a good decision. It is not a "right answer"; it is
what an expert would expect a competent advisor to notice.

Every issue must carry a short quote from the teaching note, and the
quote is checked against the teaching note text, so a profile cannot
contain an issue the expert never raised.
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Literal, Optional

import yaml
from pydantic import BaseModel, Field, field_validator

from knowledge_base.schema import DIMENSION_VOCAB
from study.common import quote_in_text


class ExpertIssue(BaseModel):
    id: str
    statement: str = Field(..., description="The issue, in one or two sentences.")
    dimension: str
    salience: Literal["core", "supporting"] = "core"
    explicit: bool = Field(True, description="True if the teaching note states the issue directly.")
    evidence_quote: str = Field(..., description="Exact words from the teaching note.")

    @field_validator("dimension")
    @classmethod
    def dimension_in_vocab(cls, v: str) -> str:
        if v not in DIMENSION_VOCAB:
            raise ValueError(f"dimension '{v}' not in {sorted(DIMENSION_VOCAB)}")
        return v


COVERAGE_LEVELS = ("explicit", "implicit", "not_represented")


class ExpertProfile(BaseModel):
    case_id: str
    status: Literal["draft", "verified"] = "draft"
    drafted_by: str = ""
    verified_by: Optional[str] = None
    notes: str = ""
    expert_disposition: str = Field("", description=(
        "What the teaching note recommends or reports as the eventual decision; "
        "a secondary variable, never the primary benchmark. Empty if none."))
    disposition_quote: str = ""
    issues: List[ExpertIssue]

    def coverage(self) -> dict:
        """Case-Dimension Coverage Matrix row (spec 6.3): a dimension is
        explicit if any explicit issue is tagged with it, implicit if only
        implicit issues are, and not represented otherwise."""
        row = {d: "not_represented" for d in sorted(DIMENSION_VOCAB)}
        for i in self.issues:
            if i.explicit:
                row[i.dimension] = "explicit"
            elif row[i.dimension] == "not_represented":
                row[i.dimension] = "implicit"
        return row

    def quote_problems(self, teaching_note: str) -> List[str]:
        """Ids of issues (and "disposition") whose quote cannot be found in
        the teaching note."""
        bad = [i.id for i in self.issues if not quote_in_text(i.evidence_quote, teaching_note)]
        if self.expert_disposition and not quote_in_text(self.disposition_quote, teaching_note):
            bad.append("disposition")
        return bad


def load_profile(path: Path) -> ExpertProfile:
    return ExpertProfile(**yaml.safe_load(Path(path).read_text(encoding="utf-8")))


def save_profile(profile: ExpertProfile, path: Path) -> None:
    Path(path).write_text(
        yaml.safe_dump(profile.model_dump(), sort_keys=False, allow_unicode=True, width=100),
        encoding="utf-8",
    )


def coverage_matrix(profiles) -> List[dict]:
    """One row per case: the coverage level of each dimension."""
    return [dict(case_id=cid, **p.coverage()) for cid, p in sorted(profiles.items())]


def load_profiles(folder: Path, verified_only: bool = False):
    profiles = {}
    for path in sorted(Path(folder).glob("*.yaml")):
        p = load_profile(path)
        if verified_only and p.status != "verified":
            continue
        profiles[p.case_id] = p
    return profiles
