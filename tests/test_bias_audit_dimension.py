"""Tests for the Bias Audit dimension (second dimension fully implemented,
after Evidence)."""
import unittest

from advisor.llm_client import MockLLMClient
from dimensions.bias_audit import BiasAuditDimension
from knowledge_base.loader import load_all
from knowledge_base.retriever import KnowledgeRetriever

SCENARIO = (
    "A VP who publicly championed 'data-driven decision-making' six months "
    "ago wants to close three stores based on one quarter of declining "
    "foot traffic, without checking whether nearby road construction "
    "explains the drop, and is under board pressure to show cost "
    "discipline quickly."
)


class TestBiasAuditDimension(unittest.TestCase):
    def setUp(self):
        self.retriever = KnowledgeRetriever(load_all())
        self.llm = MockLLMClient()
        self.dimension = BiasAuditDimension(self.retriever, self.llm)

    def test_analyze_returns_dimension_output(self):
        output = self.dimension.analyze(SCENARIO)
        self.assertEqual(output.dimension, "bias_audit")
        self.assertTrue(output.analysis)

    def test_mock_response_is_clearly_labeled(self):
        output = self.dimension.analyze(SCENARIO)
        self.assertIn("[MOCK RESPONSE", output.analysis)

    def test_retrieved_entries_are_real_knowledge_entries(self):
        output = self.dimension.analyze(SCENARIO)
        self.assertGreater(len(output.retrieved), 0)
        for entry in output.retrieved:
            self.assertTrue(entry.source_title)
            self.assertIn("bias_audit", entry.dimension_tags)

    def test_sources_named_in_the_prompt_are_always_offered(self):
        output = self.dimension.analyze("An unrelated scenario about choosing a paint color.")
        offered = {e.id for e in output.retrieved}
        self.assertIn("kahneman-lovallo-sibony-2011-bias-checklist", offered)
        self.assertIn("tversky-kahneman-1974-heuristics-and-biases", offered)

    def test_confidence_note_present(self):
        output = self.dimension.analyze(SCENARIO)
        self.assertIsNotNone(output.confidence_note)

    def test_retrieves_behavioral_grounding_for_bias_heavy_scenario(self):
        # This scenario is a near-perfect match for the Kahneman/Lovallo/
        # Sibony checklist entry; confirm retrieval actually surfaces
        # behavioral-tradition material, not just classical quotations.
        output = self.dimension.analyze(SCENARIO)
        traditions_offered = {e.tradition for e in output.retrieved}
        self.assertIn("behavioral", traditions_offered)


if __name__ == "__main__":
    unittest.main()
