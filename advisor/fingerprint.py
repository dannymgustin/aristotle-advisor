"""Fingerprints that make the study's "freeze" checkable.

STUDY_PROTOCOL.md says the advisor's prompts, the baseline prompts, the
judge's prompts and the knowledge base must not change once the study has
started. A rule like that is easy to break by accident. Every batch run
records these SHA-256 fingerprints in run_info.json, and a resumed run
refuses to continue if they changed (unless told to). The report should
list the fingerprints of the frozen configuration.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent


def advisor_prompts() -> List[Tuple[str, str]]:
    """(name, text) for every prompt the three advisory conditions use."""
    from advisor.baseline import BASELINE_SYSTEM_PROMPT, BASELINE_USER_TEMPLATE
    from advisor.factory import ALL_DIMENSION_CLASSES
    from advisor.questions import QUESTIONS_SYSTEM_PROMPT, QUESTIONS_USER_TEMPLATE
    from advisor.structured_baseline import STRUCTURED_SYSTEM_PROMPT, STRUCTURED_USER_TEMPLATE
    from dimensions.base import OUTPUT_RULES
    from gateway.gates import ALL_GATE_CLASSES, GATE_OUTPUT_RULES

    from advisor.framing import ADVISOR_FRAMING
    items = [("advisor framing (B and the Brief)", ADVISOR_FRAMING), ("dimension output rules", OUTPUT_RULES)]
    for cls in ALL_DIMENSION_CLASSES:
        items.append((f"{cls.name} system prompt", cls.SYSTEM_PROMPT))
        items.append((f"{cls.name} user template", cls.USER_PROMPT_TEMPLATE))
        items.append((f"{cls.name} pinned sources", ", ".join(cls.PINNED_IDS)))
    items.append(("gate output rules", GATE_OUTPUT_RULES))
    for cls in ALL_GATE_CLASSES:
        items.append((f"{cls.name} system prompt", cls.SYSTEM_PROMPT))
        items.append((f"{cls.name} user template", cls.USER_PROMPT_TEMPLATE))
        items.append((f"{cls.name} pinned sources", ", ".join(cls.PINNED_IDS)))
    items += [
        ("questions system prompt", QUESTIONS_SYSTEM_PROMPT),
        ("questions user template", QUESTIONS_USER_TEMPLATE),
        ("condition A system prompt", BASELINE_SYSTEM_PROMPT),
        ("condition A user template", BASELINE_USER_TEMPLATE),
        ("condition C system prompt", STRUCTURED_SYSTEM_PROMPT),
        ("condition C user template", STRUCTURED_USER_TEMPLATE),
    ]
    return items


def judge_prompts() -> List[Tuple[str, str]]:
    from study import draft_profiles, fidelity_judge, judge
    return [
        ("profile drafter system prompt", draft_profiles.SYSTEM_PROMPT),
        ("profile drafter user template", draft_profiles.USER_TEMPLATE),
        ("judge system prompt", judge.SYSTEM_PROMPT),
        ("judge user template", judge.USER_TEMPLATE),
        ("decision agreement system prompt", judge.AGREEMENT_SYSTEM),
        ("decision agreement template", judge.AGREEMENT_TEMPLATE),
        ("fidelity judge system prompt", fidelity_judge.SYSTEM_PROMPT),
        ("fidelity judge user template", fidelity_judge.USER_TEMPLATE),
    ]


def _hash_items(items) -> str:
    h = hashlib.sha256()
    for name, text in items:
        h.update(name.encode("utf-8") + b"\0" + text.encode("utf-8") + b"\0")
    return h.hexdigest()


def knowledge_base_fingerprint() -> str:
    h = hashlib.sha256()
    for path in sorted((ROOT / "knowledge_base" / "sources").glob("*.yaml")):
        h.update(path.name.encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def fingerprints() -> Dict[str, str]:
    return {
        "advisor_prompts_sha256": _hash_items(advisor_prompts()),
        "judge_prompts_sha256": _hash_items(judge_prompts()),
        "knowledge_base_sha256": knowledge_base_fingerprint(),
    }
