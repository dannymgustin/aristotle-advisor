"""Source fidelity for the Aristotle advisor's citations (spec 9.4, 14.4).

For every knowledge-base entry a dimension cited, a judge sees the entry
itself and the passage of the analysis that cites it, and decides whether
the source is represented fairly and actually does work in the analysis:

    faithful    represents the source fairly and uses it to make a point
                about this case
    distorted   overstates, misreads or misattributes the source
    decorative  cited, but the analysis would say the same without it

"Decorative philosophy" and "incorrect attribution" are failure modes the
specification names, and the cited-versus-offered check in the memorandum
cannot detect them. This can, within the limits of a model judge.
"""
from __future__ import annotations

import re
from typing import Dict, List

from advisor.llm_client import LLMClient
from advisor.memorandum import DIMENSION_TO_ELEMENT_TITLE
from knowledge_base.retriever import KnowledgeRetriever
from study.common import extract_json

SECTION_FOR = dict(DIMENSION_TO_ELEMENT_TITLE, reflection_learning="Reflection Record")
USES = ("faithful", "distorted", "decorative")

SYSTEM_PROMPT = """You check whether an AI analysis uses its cited sources honestly.
For each citation you get the source as stored in a curated library and the
passage of the analysis that cites it. Judge only how the passage uses the
source; do not judge the analysis's advice."""

USER_TEMPLATE = """{blocks}

For each citation return:
- "citation": its number
- "use": "faithful" (represents the source fairly and uses it to make a point
  about the case), "distorted" (overstates, misreads, or attributes to the
  source something it does not say), or "decorative" (cited, but the passage
  would make the same point without it)
- "quote_handling": "ok" if any words presented as a quotation match the
  source and paraphrase is not presented as quotation, "problem" otherwise,
  "none" if nothing is quoted
- "reason": one short sentence

Return only a JSON array."""


def cited_passages(body: str, entry_id: str, window: int = 2) -> str:
    """The sentences around each place the entry's id appears."""
    sentences = re.split(r"(?<=[.!?])\s+", body)
    picked = set()
    for n, sent in enumerate(sentences):
        if f"[{entry_id}]" in sent:
            picked.update(range(max(0, n - window), n + 1))
    return " ".join(sentences[n] for n in sorted(picked))


def judge_fidelity(memo_dict: dict, retriever: KnowledgeRetriever, llm: LLMClient) -> List[dict]:
    """One row per citation: dimension, entry id, use, quote_handling, reason."""
    bodies = {s["title"]: s["body"] for s in memo_dict["sections"]}
    items = []
    for dim, info in memo_dict.get("dimensions", {}).items():
        title = SECTION_FOR.get(dim)
        body = next((b for t, b in bodies.items() if title and t.startswith(title)), "")
        for entry_id in info.get("cited_source_ids", []):
            entry = retriever.by_id(entry_id)
            passage = cited_passages(body, entry_id)
            if entry is not None and passage:
                items.append((dim, entry, passage))
    if not items:
        return []
    blocks = "\n\n".join(
        f"CITATION {n}\nSource ({e.content_type.value}, {e.source_title}"
        + (f", {e.locator}" if e.locator else "") + f"):\n{e.text.strip()}\nPassage citing it:\n{p}"
        for n, (_, e, p) in enumerate(items, start=1))
    data = extract_json(llm.complete(SYSTEM_PROMPT, USER_TEMPLATE.format(blocks=blocks)))
    by_n: Dict[int, dict] = {}
    for d in data if isinstance(data, list) else data.get("citations", []):
        try:
            by_n[int(d.get("citation"))] = d
        except (TypeError, ValueError):
            continue
    rows = []
    for n, (dim, entry, _) in enumerate(items, start=1):
        d = by_n.get(n, {})
        use = str(d.get("use", "")).lower()
        rows.append({"dimension": dim, "entry_id": entry.id, "tradition": entry.tradition,
                     "use": use if use in USES else "unjudged",
                     "quote_handling": str(d.get("quote_handling", "none")).lower(),
                     "reason": str(d.get("reason", ""))})
    return rows


def fidelity_score(rows: List[dict]) -> float | None:
    judged = [r for r in rows if r["use"] in USES]
    return sum(1 for r in judged if r["use"] == "faithful") / len(judged) if judged else None
