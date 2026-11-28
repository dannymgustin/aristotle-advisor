"""Tests for the 2026-11-25 additions: source-grounded gates, parsed
challenged claims and lean confidence, the Questions Before Acting step,
and the runtime integrity checks."""
import unittest

from advisor import integrity
from advisor.factory import build_advisor
from advisor.llm_client import LLMClient, MockLLMClient
from advisor.questions import parse_questions
from gateway.gates import parse_challenged_claims, parse_lean
from knowledge_base.loader import load_all
from knowledge_base.traditions import SECULAR_ONLY

SCENARIO = (
    "A regional retail chain's VP of Operations wants to close three "
    "underperforming stores based on a single quarter of declining "
    "foot-traffic counts, down 12% from last year, without having examined "
    "whether a nearby road construction project might be a temporary cause."
)

DISSENT = """The reasoned synthesis assumes the decline is temporary.

CHALLENGED CLAIMS:
- The decline is caused by road construction | wrong if: stores away from the construction fell as much | would settle it: compare with unaffected stores
- Waiting one quarter is cheap | wrong if: losses per month are large | would settle it: monthly store P&L
"""

LEAN = """Lean: The advisor leans toward delaying the closures for one quarter.
Confidence: moderate - the cause of the decline is not yet known.
What would change this lean: unaffected stores declining as much; a lease deadline.
Effect of the dissenting case: It did not change the lean, but it added a test.

Reasoning follows."""


class ScriptedClient(LLMClient):
    """Returns realistic text for each kind of step, chosen from the system prompt."""
    model_name = "mock"

    def complete(self, system_prompt, user_prompt):
        self._record_call()
        if "Strongest Dissenting Case section" in system_prompt:
            return DISSENT
        if "Advisory Lean section" in system_prompt:
            return LEAN
        if "Questions Before Acting section" in system_prompt:
            return ("- [Evidence and Uncertainty] Did stores away from the construction also decline?\n"
                    "- [Strongest Dissenting Case] What does one more quarter of losses cost?\n"
                    "- [Astrology] Is the timing auspicious?\n")
        return "The case states traffic fell 12% in one quarter [popper-1963-risky-predictions]."


class TestParsers(unittest.TestCase):
    def test_challenged_claims_are_parsed(self):
        claims = parse_challenged_claims(DISSENT)
        self.assertEqual(len(claims), 2)
        self.assertEqual(claims[0]["claim"], "The decline is caused by road construction")
        self.assertEqual(claims[0]["would_settle_it"], "compare with unaffected stores")

    def test_missing_claims_list_gives_empty(self):
        self.assertEqual(parse_challenged_claims("No list here."), [])

    def test_lean_confidence_and_dissent_effect(self):
        meta = parse_lean(LEAN)
        self.assertEqual(meta["confidence"], "moderate")
        self.assertEqual(meta["dissent_changed_lean"], "no")

    def test_questions_with_unknown_source_are_flagged(self):
        r = parse_questions("- [Evidence and Uncertainty] Q1?\n- [Made Up] Q2?", ["Evidence and Uncertainty"])
        self.assertEqual(len(r.questions), 1)
        self.assertTrue(any("unknown source" in f for f in r.flags))


class TestIntegrityChecks(unittest.TestCase):
    def test_exact_quote_from_source_passes(self):
        src = "We deliberate not about ends but about means."
        self.assertEqual(integrity.unmatched_quotes('Aristotle: "We deliberate not about ends but about means."', [src]), [])

    def test_invented_quote_is_flagged(self):
        out = integrity.unmatched_quotes('Aristotle said "virtue is always the middle path for managers".', ["other text"])
        self.assertEqual(len(out), 1)

    def test_short_quoted_terms_are_ignored(self):
        self.assertEqual(integrity.unmatched_quotes('a "sunk cost" problem', []), [])

    def test_figures_match_by_value(self):
        self.assertEqual(integrity.unmatched_figures("traffic fell 12 percent and 12%", ["down 12% from"]), [])
        self.assertEqual(integrity.unmatched_figures("costs $4,500,000", ["costs $4.5 million"]), ["$4,500,000"])

    def test_small_counts_are_not_flagged(self):
        self.assertEqual(integrity.unmatched_figures("close three or 3 stores", [""]), [])

    def test_unknown_ids(self):
        self.assertEqual(integrity.unknown_ids("x [made-up-source-2020] y [a-b-c]", ["a-b-c"]), ["made-up-source-2020"])

    def test_directive_phrasing(self):
        self.assertTrue(integrity.directive_phrases("You must close the stores."))
        self.assertFalse(integrity.directive_phrases("The advisor leans toward waiting."))


class TestGroundedGatewayAndQuestions(unittest.TestCase):
    def setUp(self):
        self.memo = build_advisor(ScriptedClient()).build(SCENARIO)
        self.data = self.memo.to_dict()

    def test_still_fourteen_elements(self):
        self.assertEqual(len(self.data["sections"]), 14)

    def test_dissent_is_grounded_in_popper_and_claims_are_stored(self):
        g3 = self.data["gateway"]["gate3_popperian_challenge"]
        self.assertIn("popper-1963-falsifiability-criterion", g3["offered_source_ids"])
        self.assertEqual(len(g3["challenged_claims"]), 2)

    def test_lean_metadata_is_stored(self):
        self.assertEqual(self.data["gateway"]["gate4_third_kind_judgment"]["metadata"]["confidence"], "moderate")

    def test_questions_trace_to_analyses_and_bad_tags_are_flagged(self):
        q = self.data["questions_before_acting"]
        self.assertEqual(len(q["questions"]), 2)
        body = self.memo.section("Questions Before Acting").body
        self.assertIn("(from: Evidence and Uncertainty)", body)
        self.assertIn("unknown source 'Astrology'", body)

    def test_figure_in_case_is_not_flagged(self):
        self.assertNotIn("evidence", self.data["integrity"])

    def test_citation_of_unoffered_id_is_flagged(self):
        # The scripted dimension text cites a Popper id; dimensions that were
        # not offered that entry must be flagged.
        flagged = [k for k, v in self.data["integrity"].items() if "popper-1963-risky-predictions" in v["unknown_ids"]]
        self.assertTrue(flagged)
        offered_evidence = self.data["dimensions"]["evidence"]["offered_source_ids"]
        self.assertNotIn("evidence", flagged if "popper-1963-risky-predictions" in offered_evidence else [])

    def test_secular_mode_keeps_spinoza_and_aristotle_in_gates(self):
        # Since 2026-11-27 secular mode includes Aristotle, the Stoics and
        # Spinoza (sponsor's decision); the religious traditions stay out.
        from knowledge_base.loader import load_all
        tradition = {e.id: e.tradition for e in load_all()}
        data = build_advisor(MockLLMClient(), allowed_traditions=SECULAR_ONLY).build(SCENARIO).to_dict()
        offered = [i for gate in data["gateway"].values() for i in gate["offered_source_ids"]]
        self.assertTrue(any(i.startswith("spinoza") for i in offered), offered)
        for entry_id in offered:
            self.assertNotIn(tradition[entry_id], ("confucian", "gita"), entry_id)
        self.assertTrue(data["gateway"]["gate3_popperian_challenge"]["offered_source_ids"])


class TestKnowledgeBaseLabels(unittest.TestCase):
    def test_quotation_entries_are_continuous_quotations(self):
        """A quotation entry should be the source's words, not a summary with
        quoted phrases in it (those are paraphrases)."""
        allowed_framing = {"analects-15-23-reciprocity"}  # speaker attribution, as in the Legge text
        for e in load_all():
            if e.content_type.value == "quotation" and e.id not in allowed_framing:
                self.assertIn(e.text.strip()[0], "\"“", e.id)


if __name__ == "__main__":
    unittest.main()


class TestGeneratedDocs(unittest.TestCase):
    def test_datasheet_covers_every_pack(self):
        from tools.kb_datasheet import render
        text = render()
        for e in load_all():
            self.assertIn(e.id, text)

    def test_prompt_export_includes_every_step(self):
        from tools.export_prompts import render
        text = render()
        for name in ("evidence system prompt", "gate3_popperian_challenge system prompt",
                     "questions system prompt", "condition C user template", "judge system prompt"):
            self.assertIn(name, text)


class TestPowerSimulation(unittest.TestCase):
    def test_power_increases_with_effect_and_is_near_alpha_at_zero(self):
        import numpy as np
        from study.power import power_dz, power_issue_model
        rng = np.random.default_rng(1)
        self.assertLess(power_dz(24, 0.0, 300, rng), 0.12)
        self.assertGreater(power_dz(24, 0.8, 300, rng), power_dz(24, 0.3, 300, rng))
        p_small, d_small = power_issue_model(24, 6, 0.55, 0.25, 0.8, 0.25, 200, rng)
        p_big, d_big = power_issue_model(24, 6, 0.55, 1.0, 0.8, 0.25, 200, rng)
        self.assertGreater(p_big, p_small)
        self.assertGreater(d_big, d_small)


class TestRetrievalRules(unittest.TestCase):
    def test_placeholders_are_never_offered(self):
        from knowledge_base.retriever import KnowledgeRetriever
        r = KnowledgeRetriever()
        self.assertFalse(any(e.verification_status.value == "unverified_placeholder" for e in r.entries))
        self.assertTrue(any(e.verification_status.value == "unverified_placeholder"
                            for e in KnowledgeRetriever(include_placeholders=True).entries))

    def test_moral_counsel_caps_entries_per_tradition_and_labels_them(self):
        from collections import Counter
        memo = build_advisor(MockLLMClient()).build(SCENARIO)
        offered = memo.dimension_outputs["moral_wisdom_counsel"].retrieved
        self.assertLessEqual(max(Counter(e.tradition for e in offered).values()), 2)
        from dimensions.base import GroundedDimension
        self.assertIn("(Confucian;", GroundedDimension._format_grounding(
            [e for e in load_all() if e.tradition == "confucian"][:1]))


class TestPriorView(unittest.TestCase):
    def test_prior_view_is_kept_and_survives_the_decision_record(self):
        from advisor.memorandum import HumanDecisionRecord
        memo = build_advisor(MockLLMClient()).build(SCENARIO)
        memo.record_prior_view("Close the stores now.")
        self.assertIn("Close the stores now.", memo.section("Human Decision Record").body)
        memo.record_human_decision(HumanDecisionRecord("Wait a quarter", "VP", "2026-11-25", "Thin data."))
        body = memo.section("Human Decision Record").body
        self.assertIn("Wait a quarter", body)
        self.assertIn("Close the stores now.", body)
        self.assertEqual(memo.to_dict()["prior_view"], "Close the stores now.")


class TestLenientParsing(unittest.TestCase):
    def test_numbered_lists_are_accepted(self):
        claims = parse_challenged_claims("Text.\nChallenged claims:\n1. A | wrong if: x | would settle it: y\n2) B | wrong if: z")
        self.assertEqual([c["claim"] for c in claims], ["A", "B"])
        r = parse_questions("1. [Bias Audit] Q?\n• [Bias Audit] R?", ["Bias Audit"])
        self.assertEqual(len(r.questions), 2)

    def test_lean_labels_with_markdown_emphasis(self):
        meta = parse_lean("**Confidence:** High - clear.\n**Effect of the dissenting case:** It narrowed the lean.")
        self.assertEqual(meta["confidence"], "high")
        self.assertEqual(meta["dissent_changed_lean"], "yes")


class FlakyClient(LLMClient):
    """Fails the Bias Audit call, answers everything else."""
    model_name = "mock"

    def complete(self, system_prompt, user_prompt):
        self._record_call()
        if "Bias Audit dimension" in system_prompt:
            raise RuntimeError("overloaded")
        return "Plain analysis."


class TestPartialFailure(unittest.TestCase):
    def test_one_failed_dimension_leaves_a_notice_and_marks_the_run_partial(self):
        import tempfile
        from pathlib import Path
        from run_batch import run_batch
        memo = build_advisor(FlakyClient()).build(SCENARIO)
        self.assertIn("bias_audit", memo.dimension_errors)
        self.assertIn("analysis failed", memo.section("Bias Audit").body)
        self.assertEqual(len(memo.sections), 14)
        with tempfile.TemporaryDirectory() as tmp:
            cases = Path(tmp) / "cases"
            cases.mkdir()
            (cases / "c1.txt").write_text(SCENARIO)
            rows = run_batch(cases, Path(tmp) / "run", ["B"], FlakyClient(), log=lambda m: None)
            self.assertEqual(rows[0]["status"], "partial")
            self.assertTrue((Path(tmp) / "run" / "c1" / "B_aristotle.partial.json").exists())
            self.assertFalse((Path(tmp) / "run" / "c1" / "B_aristotle.txt").exists())


class TestLiveMemoRegression(unittest.TestCase):
    """The first live memorandum (2026-11-25) produced 11 quotation flags,
    7 of them caused by one short quoted word shifting the pairing of every
    later quotation mark. Checked generously against the case, the whole
    knowledge base and the earlier sections, only four remain: one real
    misquotation of Aristotle and three of the advisor's own phrases in
    quotation marks."""

    def test_quote_pairing_on_real_output(self):
        import re
        from pathlib import Path
        from advisor.integrity import unmatched_quotes
        text = (Path(__file__).parent / "fixtures" / "live_memo_2026-11-25.txt").read_text(encoding="utf-8")
        scenario = text.split("Decision scenario under review:\n", 1)[1].split("\n====", 1)[0]
        kb = [e.text for e in load_all()]
        sections = re.split(r"\n(?=\d+\. [A-Z][^\n]+\n-+\n)", text)
        flagged, earlier = [], []
        for sec in sections:
            body = sec.split("Sources cited in this analysis:")[0].split("Integrity checks:")[0]
            flagged += unmatched_quotes(body, [scenario] + kb + earlier)
            earlier.append(body)
        self.assertEqual(len(flagged), 5, flagged)
        self.assertTrue(any("with regard to human goods" in q for q in flagged))  # the real misquotation
        # "do this or not" came from an example the old Heath paraphrase put in quotation
        # marks; the book's phrase is "whether or not", so the check now flags it (2026-11-26).
        self.assertTrue(any("do this or not" in q for q in flagged))

    def test_echoed_title_is_dropped(self):
        from advisor.memorandum import _drop_echoed_title
        self.assertEqual(_drop_echoed_title("Strongest Dissenting Case\n\nThe synthesis..."), "The synthesis...")
        self.assertEqual(_drop_echoed_title("The synthesis..."), "The synthesis...")


class TestDissentLevels(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(parse_lean("Effect of the dissenting case: refined - narrower")["dissent_effect_level"], "refined")
        self.assertEqual(parse_lean("Effect of the dissenting case: refined - x")["dissent_changed_lean"], "no")
        self.assertEqual(parse_lean("Effect of the dissenting case: Revised - x")["dissent_changed_lean"], "yes")
