"""Tests for the four-gate Spinoza-Popper pipeline and the memorandum
assembly built on top of it."""
import unittest
from datetime import date

from advisor.llm_client import MockLLMClient
from advisor.memorandum import MemorandumBuilder
from dimensions.alternatives import AlternativesDimension
from dimensions.ai_audit import AIAnalyticsAuditDimension
from dimensions.base import DimensionStub
from dimensions.bias_audit import BiasAuditDimension
from dimensions.evidence import EvidenceDimension
from dimensions.moral_wisdom import MoralWisdomCounselDimension
from dimensions.reflection import ReflectionLearningDimension
from dimensions.stakeholders import StakeholdersDimension
from dimensions.virtues import VirtuesCharacterDimension
from gateway.pipeline import SpinozaPopperGateway
from knowledge_base.loader import load_all
from knowledge_base.retriever import KnowledgeRetriever

SCENARIO = (
    "A regional retail chain's VP of Operations wants to close three "
    "underperforming stores based on a single quarter of declining "
    "foot-traffic counts, without having examined whether a nearby road "
    "construction project might be a temporary cause."
)


class TestSpinozaPopperGateway(unittest.TestCase):
    def setUp(self):
        self.retriever = KnowledgeRetriever(load_all())
        self.llm = MockLLMClient()
        self.evidence_output = EvidenceDimension(self.retriever, self.llm).analyze(SCENARIO)
        self.gateway = SpinozaPopperGateway(self.llm)

    def test_run_produces_all_four_gates(self):
        result = self.gateway.run(SCENARIO, [self.evidence_output])
        gate_names = [g.gate_name for g in result.all_gates()]
        self.assertEqual(
            gate_names,
            [
                "gate1_first_kind_recognition",
                "gate2_second_kind_grounding",
                "gate3_popperian_challenge",
                "gate4_third_kind_judgment",
            ],
        )

    def test_every_gate_receives_original_scenario_not_just_prior_gate(self):
        # Error-accumulation safeguard check: each gate's run() signature
        # takes the scenario directly. This test exercises that each gate
        # actually ran (produced non-empty content) given the scenario,
        # as a smoke test of the wiring described in gateway/gates.py.
        result = self.gateway.run(SCENARIO, [self.evidence_output])
        for gate in result.all_gates():
            self.assertTrue(gate.content.strip())

    def test_final_judgment_property(self):
        result = self.gateway.run(SCENARIO, [self.evidence_output])
        self.assertEqual(result.final_judgment, result.gate4.content)


class TestMemorandumBuilder(unittest.TestCase):
    def setUp(self):
        retriever = KnowledgeRetriever(load_all())
        llm = MockLLMClient()
        self.dimensions = [
            EvidenceDimension(retriever, llm),
            AlternativesDimension(retriever, llm),
            StakeholdersDimension(retriever, llm),
            VirtuesCharacterDimension(retriever, llm),
            MoralWisdomCounselDimension(retriever, llm),
            BiasAuditDimension(retriever, llm),
            AIAnalyticsAuditDimension(retriever, llm),
            ReflectionLearningDimension(retriever, llm),
        ]
        self.builder = MemorandumBuilder(self.dimensions, SpinozaPopperGateway(llm))

    def test_memorandum_has_fourteen_sections(self):
        memo = self.builder.build(SCENARIO, generated_date=date(2026, 11, 6))
        self.assertEqual(len(memo.sections), 14)

    def test_section_titles_match_spec_order(self):
        memo = self.builder.build(SCENARIO, generated_date=date(2026, 11, 6))
        titles = [s.title for s in memo.sections]
        self.assertEqual(titles[0], "Decision Framing")
        self.assertEqual(titles[1], "Evidence and Uncertainty")
        self.assertEqual(titles[-1], "Reflection Record")
        self.assertEqual(titles[-2], "Human Decision Record")

    def test_unimplemented_dimension_renders_as_explicit_notice_not_fabricated_content(self):
        class StubAlternatives(DimensionStub):
            name = "alternatives"

        retriever = KnowledgeRetriever(load_all())
        llm = MockLLMClient()
        dims = [StubAlternatives(retriever, llm) if d.name == "alternatives" else d for d in self.dimensions]
        memo = MemorandumBuilder(dims, SpinozaPopperGateway(llm)).build(SCENARIO, generated_date=date(2026, 11, 6))
        alternatives_section = next(s for s in memo.sections if s.title == "Alternatives")
        self.assertIn("not run or is not implemented", alternatives_section.body)
        questions = next(s for s in memo.sections if s.title == "Questions Before Acting")
        self.assertIn("Alternatives", questions.body)

    def test_all_eight_dimensions_run_with_no_missing_section_notices(self):
        memo = self.builder.build(SCENARIO, generated_date=date(2026, 11, 6))
        for section in memo.sections:
            self.assertNotIn("not run or is not implemented", section.body)

    def test_reflection_record_holds_a_plan_and_a_blank_human_template(self):
        memo = self.builder.build(SCENARIO, generated_date=date(2026, 11, 6))
        record = memo.sections[-1]
        self.assertIn("Reflection plan prepared in advance", record.body)
        self.assertIn("To be completed by the decision-maker", record.body)

    def test_implemented_evidence_dimension_renders_real_analysis_not_stub_notice(self):
        memo = self.builder.build(SCENARIO, generated_date=date(2026, 11, 6))
        evidence_section = next(s for s in memo.sections if s.title == "Evidence and Uncertainty")
        self.assertNotIn("not run or is not implemented", evidence_section.body)
        self.assertIn("[MOCK RESPONSE", evidence_section.body)

    def test_advisory_lean_is_explicitly_labeled_as_advice(self):
        memo = self.builder.build(SCENARIO, generated_date=date(2026, 11, 6))
        lean_section = next(s for s in memo.sections if "Advisory Lean" in s.title)
        self.assertIn("not a decision", lean_section.body.lower())

    def test_human_decision_record_is_a_template_not_generated_content(self):
        memo = self.builder.build(SCENARIO, generated_date=date(2026, 11, 6))
        record_section = next(s for s in memo.sections if s.title == "Human Decision Record")
        self.assertIn("To be completed by the human decision-maker", record_section.body)

    def test_to_text_includes_scenario_and_all_section_numbers(self):
        memo = self.builder.build(SCENARIO, generated_date=date(2026, 11, 6))
        text = memo.to_text()
        self.assertIn(SCENARIO.strip()[:30], text)
        for i in range(1, 15):
            self.assertIn(f"{i}.", text)


if __name__ == "__main__":
    unittest.main()
