"""Score one output against one Expert Judgment Profile.

The judge sees the case narrative, the issue list, and the output with
identifying labels stripped (see common.text_for_judging_b). It never sees
the teaching note or which system wrote the output. For each issue it
returns covered / partial / missed, plus a quotation from the output as
evidence. The quotation is checked against the output: a "covered" or
"partial" verdict whose quote cannot be found is downgraded one step and
flagged, so a verdict always rests on words that are really in the output.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from advisor.llm_client import LLMClient
from study.common import extract_json, quote_in_text
from study.profiles import ExpertProfile

VERDICT_SCORE = {"covered": 1.0, "partial": 0.5, "missed": 0.0}
_DOWNGRADE = {"covered": "partial", "partial": "missed", "missed": "missed"}

SYSTEM_PROMPT = """You are an impartial evaluator of written decision advice.
You will be given a business case, a list of issues that an expert considers
important for this decision, and one piece of advice about the case. For each
issue, decide whether the advice identifies it. Judge substance, not wording:
an issue is covered if the advice recognizes it and why it matters for the
decision, even in different words. Do not reward length, structure, or
vocabulary. You do not know who or what wrote the advice."""

USER_TEMPLATE = """CASE:
<<<
{case_text}
>>>

EXPERT ISSUES:
{issues}

ADVICE TO EVALUATE:
<<<
{output_text}
>>>

For each expert issue return:
- "issue_id"
- "verdict": "covered" (identified, with its significance for the decision),
  "partial" (touched on, but the key point or its significance is missing),
  or "missed".
- "evidence": for covered or partial, an exact quotation of 5 to 40 words
  copied from the ADVICE (not from the case) that shows it; "" for missed.

Then, separately from the expert list, list the distinct substantive points
the ADVICE itself raises about this decision (at most 15; merge repeats; skip
headings, boilerplate and restatements of the case). For each give:
- "point": a few words
- "relevant": true if it is materially relevant to this decision, false if it
  is generic, tangential, padding, or moralizing that does not bear on the
  choice.

Then rate the advice as a whole, each 1 to 5:
- "reasoning_quality": does it understand why issues matter, connect them to
  the decision, recognize tradeoffs, avoid unsupported conclusions, and
  separate evidence from inference? (5 = consistently; 1 = rarely)
- "uncertainty_handling": does it acknowledge uncertainty, name missing
  information, qualify its recommendation, and avoid false precision?
- "unsupported_claims": a list of short quotations from the advice that
  state facts contradicting or not found in the case ([] if none).

Return only JSON: {{"issues": [...], "raised_points": [...],
"reasoning_quality": n, "uncertainty_handling": n, "unsupported_claims": [...]}}"""

AGREEMENT_SYSTEM = """You compare a recommendation with an expert's position on the
same business case. Judge the substance of what each recommends, not wording."""

AGREEMENT_TEMPLATE = """EXPERT POSITION:
{disposition}

RECOMMENDATION TO COMPARE:
<<<
{recommendation}
>>>

Does the recommendation favor the same course of action as the expert?
Answer with JSON only: {{"agreement": "agrees" | "partly" | "differs" | "unclear",
"reason": "one sentence"}}"""


@dataclass
class IssueVerdict:
    issue_id: str
    verdict: str
    raw_verdict: str
    evidence: str
    evidence_found: bool


@dataclass
class JudgeResult:
    verdicts: List[IssueVerdict]
    reasoning_quality: float | None
    unsupported_claims: List[str] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)
    raised_points: List[dict] = field(default_factory=list)
    uncertainty_handling: float | None = None

    @property
    def precision(self) -> float | None:
        """Share of the points the advice raised that the judge found
        materially relevant (spec 9.2)."""
        if not self.raised_points:
            return None
        return sum(1 for p in self.raised_points if p.get("relevant")) / len(self.raised_points)

    def recall(self, issue_ids=None) -> float | None:
        chosen = [v for v in self.verdicts if issue_ids is None or v.issue_id in issue_ids]
        if not chosen:
            return None
        return sum(VERDICT_SCORE[v.verdict] for v in chosen) / len(chosen)


def judge_output(case_text: str, profile: ExpertProfile, output_text: str, llm: LLMClient) -> JudgeResult:
    issues_block = "\n".join(f"- {i.id}: {i.statement}" for i in profile.issues)
    raw = llm.complete(SYSTEM_PROMPT, USER_TEMPLATE.format(
        case_text=case_text.strip(), issues=issues_block, output_text=output_text.strip()))
    data = extract_json(raw)
    if isinstance(data, list):
        data = {"issues": data}
    by_id: Dict[str, dict] = {str(d.get("issue_id")): d for d in data.get("issues", []) if isinstance(d, dict)}

    verdicts, problems = [], []
    for issue in profile.issues:
        d = by_id.get(issue.id)
        if d is None:
            problems.append(f"{issue.id}: judge gave no verdict; scored missed")
            verdicts.append(IssueVerdict(issue.id, "missed", "none", "", False))
            continue
        raw_v = str(d.get("verdict", "")).strip().lower()
        if raw_v not in VERDICT_SCORE:
            problems.append(f"{issue.id}: unknown verdict {raw_v!r}; scored missed")
            raw_v = "missed"
        evidence = str(d.get("evidence") or "")
        found = raw_v == "missed" or quote_in_text(evidence, output_text, threshold=0.85)
        final = raw_v
        if not found:
            final = _DOWNGRADE[raw_v]
            problems.append(f"{issue.id}: evidence not found in the output; {raw_v} downgraded to {final}")
        verdicts.append(IssueVerdict(issue.id, final, raw_v, evidence, found))

    def rating(key):
        value = data.get(key)
        try:
            value = float(value) if value is not None else None
        except (TypeError, ValueError):
            return None
        if value is not None and not 1 <= value <= 5:
            problems.append(f"{key} {value} out of range; ignored")
            return None
        return value

    rq, uncertainty = rating("reasoning_quality"), rating("uncertainty_handling")
    claims = [str(c) for c in data.get("unsupported_claims", []) if str(c).strip()]
    points = [{"point": str(p.get("point", "")), "relevant": bool(p.get("relevant"))}
              for p in data.get("raised_points", []) if isinstance(p, dict)][:15]
    return JudgeResult(verdicts, rq, claims, problems, points, uncertainty)


def judge_agreement(recommendation: str, disposition: str, llm: LLMClient) -> dict:
    """Secondary measure (spec 9.6): does the recommendation favor the same
    course as the expert? Kept as a separate call so the expert's position
    never reaches the issue-coverage judge."""
    if not disposition.strip():
        return {"agreement": "no expert position", "reason": ""}
    data = extract_json(llm.complete(AGREEMENT_SYSTEM, AGREEMENT_TEMPLATE.format(
        disposition=disposition.strip(), recommendation=recommendation.strip())))
    agreement = str(data.get("agreement", "unclear")).lower()
    if agreement not in ("agrees", "partly", "differs", "unclear"):
        agreement = "unclear"
    return {"agreement": agreement, "reason": str(data.get("reason", ""))}
