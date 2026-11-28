#!/usr/bin/env python3
"""Draft an Expert Judgment Profile for each case from its teaching note.

    python -m study.draft_profiles                      # all cases without a profile
    python -m study.draft_profiles --case 264105        # one case
    ARISTOTLE_LLM_MODE=anthropic python -m study.draft_profiles

Reads cases/teaching_notes/<id>.txt and writes study/profiles/<id>.yaml with
status "draft". Every issue must quote the teaching note; issues whose
quote cannot be found in it are dropped and listed.

A DRAFT IS NOT A BENCHMARK. Before a profile is used for scoring, open it
next to the teaching note, fix or delete any issue the author does not
actually raise, add any the draft missed, and change status to "verified".
analyze.py reports drafts and verified profiles separately.

The drafting model defaults to a different model from the advisor
(ARISTOTLE_STUDY_MODEL, default claude-opus-5-5). Both are Claude models;
the final report must say so.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from advisor.llm_client import AnthropicLLMClient, LLMClient, MockLLMClient
from knowledge_base.schema import DIMENSION_VOCAB
from study.common import DEFAULT_STUDY_MODEL, extract_json
from study.profiles import ExpertIssue, ExpertProfile, save_profile

ROOT = Path(__file__).resolve().parent.parent

SYSTEM_PROMPT = """You are helping build a benchmark for evaluating decision advice.
You will read the teaching note a case author wrote for instructors. Your job
is to list the consequential issues THE AUTHOR treats as important for making
a good decision in the case. Report the author's view, not your own: do not
add issues the teaching note does not raise, and do not judge the case
yourself."""

USER_TEMPLATE = """Teaching note for case {case_id}:
<<<
{teaching_note}
>>>

List 6 to 12 consequential issues the author expects a competent analysis of
this case to identify. For each, give:
- "statement": the issue in one or two plain sentences, specific to this case.
- "dimension": exactly one of {dimensions}. Meaning: evidence = quality and
  sufficiency of information; alternatives = options considered or missing;
  stakeholders = who is affected and how; virtues_character = character,
  integrity, leadership qualities; moral_wisdom_counsel = ethical
  obligations and right action; bias_audit = cognitive bias or flawed
  reasoning; ai_analytics_audit = reliance on data, metrics, models or
  analytics; reflection_learning = lessons and what to learn or review.
- "salience": "core" if the author treats it as central, else "supporting".
- "explicit": true if the teaching note states it directly, false if it is
  clearly implied.
- "evidence_quote": an exact quotation of 8 to 40 words copied from the
  teaching note that shows the author raises this issue.

Also report the author's view of what the decision-maker should do (or, for a
case told after the fact, what was decided and whether the author endorses
it), in one sentence, with an exact quotation of 8 to 40 words that supports
it. If the teaching note takes no position, use "" for both.

Return only JSON:
{{"issues": [objects with exactly the keys above],
 "expert_disposition": "...", "disposition_quote": "..."}}"""


def draft_profile(case_id: str, teaching_note: str, llm: LLMClient):
    """Return (profile, dropped_issue_statements, errors)."""
    raw = llm.complete(SYSTEM_PROMPT, USER_TEMPLATE.format(
        case_id=case_id, teaching_note=teaching_note.strip(), dimensions=sorted(DIMENSION_VOCAB)))
    data = extract_json(raw)
    items = data.get("issues", []) if isinstance(data, dict) else data
    disposition = str(data.get("expert_disposition") or "") if isinstance(data, dict) else ""
    disposition_quote = str(data.get("disposition_quote") or "") if isinstance(data, dict) else ""
    issues, errors = [], []
    for n, item in enumerate(items, start=1):
        try:
            issues.append(ExpertIssue(id=f"{case_id}-{n:02d}", **{
                k: item[k] for k in ("statement", "dimension", "salience", "explicit", "evidence_quote")}))
        except Exception as exc:
            errors.append(f"item {n}: {exc}".splitlines()[0])
    profile = ExpertProfile(case_id=case_id, status="draft", drafted_by=llm.model_name, issues=issues,
                            expert_disposition=disposition, disposition_quote=disposition_quote)
    bad = set(profile.quote_problems(teaching_note))
    dropped = [i.statement for i in profile.issues if i.id in bad]
    profile.issues = [i for i in profile.issues if i.id not in bad]
    if "disposition" in bad:
        dropped.append(f"expert disposition: {profile.expert_disposition}")
        profile.expert_disposition, profile.disposition_quote = "", ""
    return profile, dropped, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--notes", default=str(ROOT / "cases_clean" / "teaching_notes"),
                        help="teaching notes to draft from (default: the cleaned notes from cases/clean_cases.py)")
    parser.add_argument("--out", default=str(ROOT / "study" / "profiles"))
    parser.add_argument("--case", action="append", help="only this case id (repeatable)")
    parser.add_argument("--force", action="store_true", help="overwrite existing profiles")
    args = parser.parse_args()

    if (os.environ.get("ARISTOTLE_LLM_MODE") or "mock").lower() == "anthropic":
        llm = AnthropicLLMClient(model=os.environ.get("ARISTOTLE_STUDY_MODEL") or DEFAULT_STUDY_MODEL)
    else:
        llm = MockLLMClient()
        print("Mock mode: no real drafting happens. Set ARISTOTLE_LLM_MODE=anthropic.")
        return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    notes = sorted(Path(args.notes).glob("*.txt"))
    if args.case:
        notes = [p for p in notes if p.stem in args.case]
    if not notes:
        print("No teaching notes found. Run cases/prepare_cases.py, then cases/clean_cases.py.")
        return 1
    for path in notes:
        target = out / f"{path.stem}.yaml"
        if target.exists() and not args.force:
            print(f"{path.stem}: profile exists, skipped")
            continue
        try:
            profile, dropped, errors = draft_profile(path.stem, path.read_text(encoding="utf-8"), llm)
        except Exception as exc:
            print(f"{path.stem}: FAILED ({type(exc).__name__}: {exc})")
            continue
        save_profile(profile, target)
        print(f"{path.stem}: {len(profile.issues)} issues drafted"
              + (f", {len(dropped)} dropped (quote not found in teaching note)" if dropped else "")
              + (f", {len(errors)} malformed" if errors else ""))
    usage = llm.usage()
    print(f"[{usage['calls']} calls, estimated cost "
          f"{'unknown' if usage['estimated_cost_usd'] is None else '$%.2f' % usage['estimated_cost_usd']}]")
    print("Next: verify every draft against its teaching note and set status: verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
