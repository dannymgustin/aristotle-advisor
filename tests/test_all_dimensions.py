"""Checks every one of the eight dimensions against the same contract."""
import unittest

from advisor.llm_client import MockLLMClient
from dimensions.ai_audit import AIAnalyticsAuditDimension
from dimensions.alternatives import AlternativesDimension
from dimensions.bias_audit import BiasAuditDimension
from dimensions.evidence import EvidenceDimension
from dimensions.moral_wisdom import MoralWisdomCounselDimension
from dimensions.reflection import ReflectionLearningDimension
from dimensions.stakeholders import StakeholdersDimension
from dimensions.virtues import VirtuesCharacterDimension
from knowledge_base.loader import load_all
from knowledge_base.retriever import KnowledgeRetriever
from knowledge_base.schema import DIMENSION_VOCAB

ALL_DIMENSIONS = [
    EvidenceDimension,
    AlternativesDimension,
    StakeholdersDimension,
    VirtuesCharacterDimension,
    MoralWisdomCounselDimension,
    BiasAuditDimension,
    AIAnalyticsAuditDimension,
    ReflectionLearningDimension,
]
SCENARIO = "A VP wants to close three stores based on one quarter of declining foot traffic, eliminating 47 jobs."


class TestEveryDimension(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.retriever = KnowledgeRetriever(load_all())
        cls.llm = MockLLMClient()

    def test_the_eight_dimensions_match_the_fixed_vocabulary(self):
        self.assertEqual({d.name for d in ALL_DIMENSIONS}, DIMENSION_VOCAB)

    def test_each_dimension_runs_and_reports_its_own_name(self):
        for dim_cls in ALL_DIMENSIONS:
            with self.subTest(dimension=dim_cls.name):
                output = dim_cls(self.retriever, self.llm).analyze(SCENARIO)
                self.assertEqual(output.dimension, dim_cls.name)
                self.assertTrue(output.analysis)
                self.assertIsNotNone(output.confidence_note)

    def test_every_pinned_source_exists_and_is_tagged_for_its_dimension(self):
        for dim_cls in ALL_DIMENSIONS:
            for entry_id in dim_cls.PINNED_IDS:
                with self.subTest(dimension=dim_cls.name, entry=entry_id):
                    entry = self.retriever.by_id(entry_id)
                    self.assertIsNotNone(entry, f"{entry_id} is not in the knowledge base")
                    self.assertIn(dim_cls.name, entry.dimension_tags)

    def test_each_dimension_is_offered_only_sources_tagged_for_it(self):
        for dim_cls in ALL_DIMENSIONS:
            with self.subTest(dimension=dim_cls.name):
                output = dim_cls(self.retriever, self.llm).analyze(SCENARIO)
                self.assertGreater(len(output.retrieved), 0)
                self.assertLessEqual(len(output.retrieved), len(dim_cls.PINNED_IDS) + dim_cls.TOP_K)
                for entry in output.retrieved:
                    self.assertIn(dim_cls.name, entry.dimension_tags)

    def test_prompts_carry_the_scenario_and_grounding_placeholders(self):
        for dim_cls in ALL_DIMENSIONS:
            with self.subTest(dimension=dim_cls.name):
                self.assertIn("{scenario}", dim_cls.USER_PROMPT_TEMPLATE)
                self.assertIn("{grounding}", dim_cls.USER_PROMPT_TEMPLATE)
                self.assertTrue(dim_cls.SYSTEM_PROMPT.strip())


if __name__ == "__main__":
    unittest.main()
