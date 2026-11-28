"""One place that wires the whole advisor together, so the command-line
demo, the batch runner, the Streamlit app, and the tests all build it the
same way."""
from __future__ import annotations

import os

from typing import Iterable, Optional

from advisor.llm_client import LLMClient, get_llm_client
from advisor.memorandum import MemorandumBuilder
from dimensions.ai_audit import AIAnalyticsAuditDimension
from dimensions.alternatives import AlternativesDimension
from dimensions.bias_audit import BiasAuditDimension
from dimensions.evidence import EvidenceDimension
from dimensions.moral_wisdom import MoralWisdomCounselDimension
from dimensions.reflection import ReflectionLearningDimension
from dimensions.stakeholders import StakeholdersDimension
from dimensions.virtues import VirtuesCharacterDimension
from gateway.pipeline import SpinozaPopperGateway
from knowledge_base.loader import load_all
from knowledge_base.retriever import KnowledgeRetriever

ALL_DIMENSION_CLASSES = [
    EvidenceDimension,
    AlternativesDimension,
    StakeholdersDimension,
    VirtuesCharacterDimension,
    MoralWisdomCounselDimension,
    BiasAuditDimension,
    AIAnalyticsAuditDimension,
    ReflectionLearningDimension,
]


def make_retriever() -> KnowledgeRetriever:
    """TF-IDF by default; ARISTOTLE_RETRIEVER=bm25 selects BM25 for a
    sensitivity run (see study/retrieval_audit.py)."""
    kind = (os.environ.get("ARISTOTLE_RETRIEVER") or "tfidf").strip().lower()
    if kind == "bm25":
        from knowledge_base.bm25 import BM25Retriever
        return BM25Retriever(load_all())
    if kind != "tfidf":
        raise ValueError(f"Unknown ARISTOTLE_RETRIEVER '{kind}'; expected 'tfidf' or 'bm25'.")
    return KnowledgeRetriever(load_all())


def build_advisor(
    llm_client: Optional[LLMClient] = None,
    allowed_traditions: Optional[Iterable[str]] = None,
    retriever: Optional[KnowledgeRetriever] = None,
) -> MemorandumBuilder:
    """Return a ready-to-use MemorandumBuilder.

    llm_client: defaults to whatever ARISTOTLE_LLM_MODE selects (mock unless
    set to "anthropic").
    allowed_traditions: None means every tradition; otherwise only entries
    from the named traditions are offered to the model.
    """
    llm = llm_client or get_llm_client()
    kb = retriever or make_retriever()
    dimensions = [cls(kb, llm, allowed_traditions=allowed_traditions) for cls in ALL_DIMENSION_CLASSES]
    gateway = SpinozaPopperGateway(llm, retriever=kb, allowed_traditions=allowed_traditions)
    return MemorandumBuilder(dimensions, gateway)
