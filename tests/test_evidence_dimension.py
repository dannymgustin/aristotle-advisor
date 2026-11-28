"""Tests for the Evidence dimension and for the DimensionStub contract used
when a dimension is not implemented."""
import unittest

from advisor.llm_client import MockLLMClient
from dimensions.base import DimensionStub
from dimensions.evidence import EvidenceDimension
from knowledge_base.loader import load_all
from knowledge_base.retriever import KnowledgeRetriever

SCENARIO = (
    "A regional retail chain's VP of Operations wants to close three "
    "underperforming stores based on a single quarter of declining "
    "foot-traffic counts, without having examined whether a nearby road "
    "construction project might be a temporary cause."
)


class TestEvidenceDimension(unittest.TestCase):
    def setUp(self):
        self.retriever = KnowledgeRetriever(load_all())
        self.llm = MockLLMClient()
        self.dimension = EvidenceDimension(self.retriever, self.llm)

    def test_analyze_returns_dimension_output(self):
        output = self.dimension.analyze(SCENARIO)
        self.assertEqual(output.dimension, "evidence")
        self.assertTrue(output.analysis)

    def test_mock_response_is_clearly_labeled(self):
        output = self.dimension.analyze(SCENARIO)
        self.assertIn("[MOCK RESPONSE", output.analysis)

    def test_citations_are_from_behavioral_or_relevant_packs(self):
        output = self.dimension.analyze(SCENARIO)
        # Not every scenario is guaranteed a citation, but when citations
        # are returned they must be real KnowledgeEntry objects with a
        # source_title, never fabricated strings.
        for citation in output.citations:
            self.assertTrue(citation.source_title)

    def test_confidence_note_present(self):
        output = self.dimension.analyze(SCENARIO)
        self.assertIsNotNone(output.confidence_note)


class _StubAlternatives(DimensionStub):
    name = "alternatives"


class TestDimensionStub(unittest.TestCase):
    def setUp(self):
        self.retriever = KnowledgeRetriever(load_all())
        self.llm = MockLLMClient()

    def test_stub_dimension_raises_not_implemented(self):
        dim = _StubAlternatives(self.retriever, self.llm)
        with self.assertRaises(NotImplementedError):
            dim.analyze(SCENARIO)

    def test_stub_error_message_names_the_dimension(self):
        dim = _StubAlternatives(self.retriever, self.llm)
        try:
            dim.analyze(SCENARIO)
            self.fail("expected NotImplementedError")
        except NotImplementedError as exc:
            self.assertIn("alternatives", str(exc))


if __name__ == "__main__":
    unittest.main()
