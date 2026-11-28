"""Tests for the citation-honesty and truncation fixes made after the first
live run (2026-11-11): cited vs. merely retrieved sources, the duplicated
title in citation lines, and the visible notice on cut-off output."""
import unittest

from advisor.llm_client import LLMClient, MockLLMClient, TRUNCATION_NOTICE, mark_if_truncated
from dimensions.base import citation_line
from dimensions.bias_audit import BiasAuditDimension
from knowledge_base.loader import load_all
from knowledge_base.retriever import KnowledgeRetriever

SCENARIO = "A VP wants to close three stores based on one quarter of declining foot traffic."
CITED_ID = "kahneman-lovallo-sibony-2011-bias-checklist"


class CitingClient(LLMClient):
    """Stand-in model that cites exactly one real id and one made-up id."""

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        return (
            f"The process should be reviewed with a checklist [{CITED_ID}]. "
            "A second claim cites something never offered [made-up-source-2020]."
        )


class TestCitedVersusRetrieved(unittest.TestCase):
    def setUp(self):
        self.retriever = KnowledgeRetriever(load_all())

    def test_only_entries_referenced_by_id_count_as_cited(self):
        output = BiasAuditDimension(self.retriever, CitingClient()).analyze(SCENARIO)
        self.assertEqual([c.id for c in output.citations], [CITED_ID])
        self.assertGreater(len(output.retrieved), 1)

    def test_made_up_ids_are_never_counted_as_citations(self):
        output = BiasAuditDimension(self.retriever, CitingClient()).analyze(SCENARIO)
        self.assertNotIn("made-up-source-2020", [c.id for c in output.citations])

    def test_uncited_summary_excludes_the_cited_entry(self):
        output = BiasAuditDimension(self.retriever, CitingClient()).analyze(SCENARIO)
        self.assertFalse(any(CITED_ID in line for line in output.uncited_summary()))
        self.assertEqual(len(output.uncited_summary()), len(output.retrieved) - 1)

    def test_analysis_citing_nothing_is_flagged(self):
        output = BiasAuditDimension(self.retriever, MockLLMClient()).analyze(SCENARIO)
        self.assertEqual(output.citations, [])
        self.assertTrue(any("cited none" in f for f in output.flags))

    def test_model_is_shown_entry_ids_and_told_to_cite_them(self):
        seen = {}

        class Recorder(LLMClient):
            def complete(self, system_prompt, user_prompt):
                seen["system"], seen["user"] = system_prompt, user_prompt
                return "ok"

        BiasAuditDimension(self.retriever, Recorder()).analyze(SCENARIO)
        self.assertIn(f"[{CITED_ID}]", seen["user"])
        self.assertIn("bracketed id", seen["system"])


class TestCitationLine(unittest.TestCase):
    def test_title_is_not_repeated_when_locator_already_starts_with_it(self):
        entry = KnowledgeRetriever(load_all()).by_id("marcus-aurelius-meditations-2-5-present-action")
        self.assertEqual(citation_line(entry), "Meditations, Book II, Section 5")

    def test_entry_without_locator_uses_title(self):
        entry = KnowledgeRetriever(load_all()).by_id("argyris-schon-1978-double-loop-learning")
        self.assertEqual(citation_line(entry), "Organizational Learning: A Theory of Action Perspective")


class TestTruncationNotice(unittest.TestCase):
    def test_notice_added_when_output_hit_the_token_cap(self):
        self.assertTrue(mark_if_truncated("Half a sent", "max_tokens").endswith(TRUNCATION_NOTICE))

    def test_complete_output_is_left_untouched(self):
        self.assertEqual(mark_if_truncated("A full answer.", "end_turn"), "A full answer.")


if __name__ == "__main__":
    unittest.main()
