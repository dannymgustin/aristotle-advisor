"""BM25 ranking as an alternative to the default TF-IDF retriever.

Used by the retrieval audit (study/retrieval_audit.py) and, when
ARISTOTLE_RETRIEVER=bm25 is set, by the advisor itself, so a sensitivity
run can show whether the ranking method changes the study's results.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import List

import numpy as np

from knowledge_base.retriever import KnowledgeRetriever
from knowledge_base.schema import KnowledgeEntry

_TOKEN = re.compile(r"[a-z]{3,}")
_STOP = {"the", "and", "for", "that", "with", "this", "are", "was", "but", "not", "from", "has", "have", "its",
         "his", "her", "they", "their", "will", "would", "can", "one", "two", "all", "any", "who", "what", "which"}


def _tokens(text):
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


class BM25Retriever(KnowledgeRetriever):
    """Okapi BM25 (k1 1.5, b 0.75) over the same indexed text."""

    def __init__(self, entries=None, k1=1.5, b=0.75, include_placeholders=False):
        super().__init__(entries, include_placeholders=include_placeholders)
        self.k1, self.b = k1, b
        self._docs = [_tokens(t) for t in self._corpus]
        self._avg = float(np.mean([len(d) for d in self._docs])) or 1.0
        df = Counter(t for d in self._docs for t in set(d))
        n = len(self._docs)
        self._idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def search(self, query, *, dimension_tag=None, tradition=None, top_k=5) -> List[KnowledgeEntry]:
        q = _tokens(query)
        scored = []
        for i, e in enumerate(self.entries):
            if dimension_tag and dimension_tag not in e.dimension_tags:
                continue
            if tradition and e.tradition != tradition:
                continue
            tf = Counter(self._docs[i])
            dl = len(self._docs[i])
            s = sum(self._idf.get(t, 0) * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * dl / self._avg))
                    for t in q if t in tf)
            if s > 0:
                scored.append((s, i))
        scored.sort(reverse=True)
        return [self.entries[i] for _, i in scored[:top_k]]
