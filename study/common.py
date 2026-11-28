"""Shared helpers for the validation study: reading model JSON, checking
that a quoted passage really appears in a text, and preparing an output for
blind scoring."""
from __future__ import annotations

import difflib
import json
import re
import unicodedata

# The advisor runs on one model; the study's drafting and judging steps use
# a different one by default, so the system is not grading itself with the
# same model. Both are still Claude models, which the report must state.
DEFAULT_STUDY_MODEL = "claude-opus-5-5"


def extract_json(text: str):
    """Return the first JSON object or array in a model response.

    Models sometimes wrap JSON in prose or code fences; this finds the first
    balanced {...} or [...] that parses. Raises ValueError if none does.
    """
    text = re.sub(r"```(?:json)?", "", text)
    # Try candidate start positions in order of appearance, so an object
    # that contains an array is returned whole rather than the inner array.
    for start in (i for i, ch in enumerate(text) if ch in "[{"):
        opener = text[start]
        closer = "]" if opener == "[" else "}"
        depth, in_str, escape = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == opener:
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except json.JSONDecodeError:
                        break
    raise ValueError("no JSON found in model response")


# One definition of quotation matching, shared with the advisor's runtime
# integrity checks, so the study and the memorandum agree on what counts as
# a match.
from advisor.integrity import normalize, quote_in_text  # noqa: E402,F401


# Lines in the advisor's memorandum that would reveal which system wrote it,
# or that are templates rather than analysis.
_B_DROP_SECTIONS = {"Human Decision Record"}
_B_DROP_LINE_RE = re.compile(
    r"^\s*(?:Sources cited in this (?:analysis|plan):|Offered to the model but not cited:|"
    r"\s*- .*\[[a-z0-9][a-z0-9\-]+\]\s*$|\(none\)\s*$)",
    re.IGNORECASE,
)


def text_for_judging_b(memo_dict: dict) -> str:
    """The advisor's analysis with section titles, source lists, entry ids,
    the restated scenario and the blank human templates removed.

    The restated scenario must go: otherwise a judge could find "evidence"
    for an issue in the case text the memorandum repeats, not in the
    analysis. Formatting differences between the two systems remain and
    are a stated limitation of the blinding.
    """
    parts = []
    for section in memo_dict["sections"]:
        if section["title"] in _B_DROP_SECTIONS:
            continue
        body = section["body"]
        if section["title"] == "Reflection Record":
            body = body.split("[To be completed by the decision-maker")[0]
        # Automatic flags are about the system, not advice; they would also
        # reveal which condition wrote the text.
        body = body.split("Flags raised during analysis:")[0]
        body = body.split("Integrity checks:")[0]
        lines = [ln for ln in body.splitlines() if not _B_DROP_LINE_RE.match(ln)]
        body = "\n".join(lines)
        body = re.sub(r"\s*\[[a-z0-9][a-z0-9\-]{6,}\]", "", body)
        body = body.replace(
            "The following is advice offered for the human decision-maker's consideration. "
            "It is not a decision, and the advisor is not accountable for what is ultimately "
            "decided -- the decision-maker is.", "")
        if body.strip():
            parts.append(body.strip())
    return "\n\n".join(parts)


def text_for_judging_a(text: str) -> str:
    return text.strip()
