"""Tests for the knowledge base schema, loader, and retriever.

These are the tests that actually enforce the integrity rules this rebuild
was meant to fix: every quotation must carry a locator and source_url, and
a bad entry must fail loudly at load time rather than surface later as a
silently-empty retrieval result.
"""
import unittest

from pydantic import ValidationError

from knowledge_base.loader import KnowledgeBaseLoadError, load_all, load_by_tradition
from knowledge_base.retriever import KnowledgeRetriever
from knowledge_base.schema import ContentType, KnowledgeEntry, VerificationStatus


class TestSchema(unittest.TestCase):
    def test_valid_quotation_entry(self):
        entry = KnowledgeEntry(
            id="test-valid-quotation",
            tradition="stoic",
            dimension_tags=["bias_audit"],
            content_type=ContentType.QUOTATION,
            verification_status=VerificationStatus.FETCHED_FROM_PRIMARY_SOURCE,
            text="Some quoted text.",
            locator="Book I, Section 1",
            source_title="Example Source",
            source_url="https://example.com/source",
        )
        self.assertEqual(entry.tradition, "stoic")

    def test_quotation_without_locator_raises(self):
        with self.assertRaises(ValidationError):
            KnowledgeEntry(
                id="test-bad-quotation",
                tradition="stoic",
                dimension_tags=["bias_audit"],
                content_type=ContentType.QUOTATION,
                verification_status=VerificationStatus.FETCHED_FROM_PRIMARY_SOURCE,
                text="Some quoted text with no locator or source_url.",
                source_title="Example Source",
            )

    def test_quotation_without_source_url_raises(self):
        with self.assertRaises(ValidationError):
            KnowledgeEntry(
                id="test-bad-quotation-2",
                tradition="stoic",
                dimension_tags=["bias_audit"],
                content_type=ContentType.QUOTATION,
                verification_status=VerificationStatus.FETCHED_FROM_PRIMARY_SOURCE,
                text="Some quoted text with a locator but no source_url.",
                locator="Book I, Section 1",
                source_title="Example Source",
            )

    def test_paraphrase_does_not_require_locator(self):
        entry = KnowledgeEntry(
            id="test-paraphrase",
            tradition="behavioral",
            dimension_tags=["bias_audit"],
            content_type=ContentType.PARAPHRASE,
            verification_status=VerificationStatus.PARAPHRASE_WITH_CITATION,
            text="A paraphrased idea.",
            source_title="Example Source",
        )
        self.assertIsNone(entry.locator)

    def test_checked_paraphrase_requires_page_numbers(self):
        with self.assertRaises(ValidationError):
            KnowledgeEntry(
                id="test-checked-no-pages",
                tradition="behavioral",
                dimension_tags=["bias_audit"],
                content_type=ContentType.PARAPHRASE,
                verification_status=VerificationStatus.PARAPHRASE_CHECKED_AGAINST_SOURCE,
                text="A paraphrase claimed to be checked, with no page numbers.",
                source_title="Example Source",
                source_url="https://example.com/source",
            )

    def test_unknown_tradition_rejected(self):
        with self.assertRaises(ValidationError):
            KnowledgeEntry(
                id="test-bad-tradition",
                tradition="not_a_real_tradition",
                dimension_tags=["bias_audit"],
                content_type=ContentType.INTERPRETATION,
                verification_status=VerificationStatus.UNVERIFIED_PLACEHOLDER,
                text="Text.",
                source_title="Example Source",
            )

    def test_unknown_dimension_tag_rejected(self):
        with self.assertRaises(ValidationError):
            KnowledgeEntry(
                id="test-bad-tag",
                tradition="stoic",
                dimension_tags=["not_a_real_dimension"],
                content_type=ContentType.INTERPRETATION,
                verification_status=VerificationStatus.UNVERIFIED_PLACEHOLDER,
                text="Text.",
                source_title="Example Source",
            )


class TestLoader(unittest.TestCase):
    def test_load_all_succeeds_on_real_source_packs(self):
        entries = load_all()
        self.assertGreater(len(entries), 0)

    def test_every_tradition_in_vocab_is_represented_or_absent_cleanly(self):
        # behavioral.yaml was added for Kahneman/Simon/Argyris/Schon; confirm
        # it actually loaded rather than silently failing to parse.
        by_trad = load_by_tradition()
        self.assertIn("behavioral", by_trad)
        self.assertIn("aristotelian", by_trad)
        self.assertIn("spinoza", by_trad)
        self.assertIn("stoic", by_trad)
        self.assertIn("confucian", by_trad)
        self.assertIn("gita", by_trad)

    def test_no_duplicate_ids_across_files(self):
        entries = load_all()
        ids = [e.id for e in entries]
        self.assertEqual(len(ids), len(set(ids)), "duplicate entry ids found across source packs")

    def test_every_quotation_entry_has_locator_and_source_url(self):
        # Re-asserts the integrity invariant at the whole-knowledge-base
        # level, not just the single-entry level in TestSchema.
        for entry in load_all():
            if entry.content_type == ContentType.QUOTATION:
                self.assertTrue(entry.locator, f"{entry.id} is a quotation missing a locator")
                self.assertTrue(entry.source_url, f"{entry.id} is a quotation missing a source_url")


class TestRetriever(unittest.TestCase):
    def setUp(self):
        self.retriever = KnowledgeRetriever(load_all())

    def test_search_returns_results_for_relevant_query(self):
        results = self.retriever.search("bias in judgment and decision making", top_k=3)
        self.assertGreater(len(results), 0)

    def test_search_respects_dimension_tag_filter(self):
        results = self.retriever.search("evidence", dimension_tag="evidence", top_k=5)
        for entry in results:
            self.assertIn("evidence", entry.dimension_tags)

    def test_by_dimension_returns_only_tagged_entries(self):
        results = self.retriever.by_dimension("bias_audit")
        self.assertGreater(len(results), 0)
        for entry in results:
            self.assertIn("bias_audit", entry.dimension_tags)

    def test_retriever_rejects_empty_entry_list(self):
        with self.assertRaises(ValueError):
            KnowledgeRetriever([])


if __name__ == "__main__":
    unittest.main()
