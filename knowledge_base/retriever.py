"""TF-IDF retrieval over the loaded knowledge base.

Deliberately simple: this is Phase 1, and a lexical retriever (scikit-learn's
TfidfVectorizer plus cosine similarity) is enough to prove that a dimension
module can ask a question in plain language and get back a short list of
relevant, *already-validated* KnowledgeEntry objects with their citations
intact. Swapping this for embedding-based retrieval later is a contained
change: only this file's `search` method needs to know, since dimensions
only ever call `KnowledgeRetriever.search(...)`.
"""
from __future__ import annotations

from typing import List, Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from knowledge_base.loader import load_all
from knowledge_base.schema import KnowledgeEntry, VerificationStatus


class KnowledgeRetriever:
    def __init__(self, entries: Optional[List[KnowledgeEntry]] = None, include_placeholders: bool = False):
        """include_placeholders: entries graded unverified_placeholder are
        not citable (see schema.py), so by default they are never offered to
        the model. They stay in the YAML files and the datasheet."""
        entries = entries if entries is not None else load_all()
        if not include_placeholders:
            entries = [e for e in entries if e.verification_status != VerificationStatus.UNVERIFIED_PLACEHOLDER]
        self.entries: List[KnowledgeEntry] = entries
        if not self.entries:
            raise ValueError("KnowledgeRetriever got zero entries; knowledge base is empty.")

        self._corpus = [self._entry_to_text(e) for e in self.entries]
        self._vectorizer = TfidfVectorizer(stop_words="english")
        self._matrix = self._vectorizer.fit_transform(self._corpus)

    @staticmethod
    def _entry_to_text(entry: KnowledgeEntry) -> str:
        """Flatten an entry into the text the vectorizer indexes.

        Includes the tags and tradition so a query like "bias audit
        stoic" scores well, not just verbatim overlap with the quotation
        text itself.
        """
        parts = [
            entry.text,
            entry.tradition,
            " ".join(entry.dimension_tags),
            entry.notes or "",
        ]
        return " ".join(parts)

    def search(
        self,
        query: str,
        *,
        dimension_tag: Optional[str] = None,
        tradition: Optional[str] = None,
        top_k: int = 5,
    ) -> List[KnowledgeEntry]:
        """Return up to top_k entries most relevant to query.

        dimension_tag / tradition filter the candidate pool *before*
        ranking, so a dimension module can ask "only show me entries
        tagged bias_audit" rather than relying on ranking alone to push
        irrelevant traditions out of the results.
        """
        candidate_idxs = [
            i
            for i, e in enumerate(self.entries)
            if (dimension_tag is None or dimension_tag in e.dimension_tags)
            and (tradition is None or e.tradition == tradition)
        ]
        if not candidate_idxs:
            return []

        query_vec = self._vectorizer.transform([query])
        sims = cosine_similarity(query_vec, self._matrix[candidate_idxs]).flatten()

        ranked = sorted(zip(candidate_idxs, sims), key=lambda pair: pair[1], reverse=True)
        return [self.entries[idx] for idx, score in ranked[:top_k] if score > 0]

    def by_id(self, entry_id: str) -> Optional[KnowledgeEntry]:
        """Look up one entry by its id, or None if it does not exist."""
        for e in self.entries:
            if e.id == entry_id:
                return e
        return None

    def by_dimension(self, dimension_tag: str) -> List[KnowledgeEntry]:
        """All entries tagged with a given dimension, unranked. Useful when a
        dimension module wants to see everything available rather than a
        query-ranked subset."""
        return [e for e in self.entries if dimension_tag in e.dimension_tags]
