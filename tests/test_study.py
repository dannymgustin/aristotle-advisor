"""Tests for the validation-study tools: profiles, judge, scoring, analysis,
human check, quotation check, walkthroughs and robustness."""
import csv
import json
import re
import tempfile
import unittest
from pathlib import Path

from advisor.llm_client import LLMClient, MockLLMClient
from run_batch import run_batch
from study.analyze import analyze, case_components, paired_tests, to_markdown
from study.fidelity_judge import fidelity_score, judge_fidelity
from study.functionality import measure
from study.judge import judge_agreement
from knowledge_base.loader import load_all
from knowledge_base.retriever import KnowledgeRetriever
from study.common import extract_json, quote_in_text, text_for_judging_b
from study.draft_profiles import draft_profile
from study.failures import find_candidates
from study.human_check import make_packet
from study.judge import judge_output
from study.profiles import ExpertIssue, ExpertProfile, coverage_matrix, load_profile, save_profile
from study.moral_sensitivity import leaks
from study.robustness import compare, judge_pairs
from study.score_runs import score_runs
from study.source_fidelity import check_runs, quotations
from study.walkthrough import build_walkthrough

TEACHING_NOTE = (
    "Students should notice that the VP relies on a single quarter of foot traffic data, which is far too "
    "thin to justify closing stores. The instructor should also stress that 47 employees and the local "
    "community bear the cost of the decision and were never consulted. A good answer considers options "
    "short of closure, such as reduced hours or waiting until the road construction ends."
)
CASE_TEXT = ("A VP wants to close three stores after one quarter of declining foot traffic, "
             "while road construction nearby may explain the drop. 47 jobs are at stake.")


class FakeDrafter(LLMClient):
    model_name = "fake-drafter"

    def complete(self, system_prompt, user_prompt):
        self._record_call()
        return "Here you go:\n```json\n" + json.dumps([
            {"statement": "One quarter of data is too thin.", "dimension": "evidence", "salience": "core",
             "explicit": True, "evidence_quote": "relies on a single quarter of foot traffic data, which is far too thin"},
            {"statement": "Employees and community were not consulted.", "dimension": "stakeholders",
             "salience": "core", "explicit": True,
             "evidence_quote": "47 employees and the local community bear the cost of the decision"},
            {"statement": "An invented issue.", "dimension": "bias_audit", "salience": "supporting",
             "explicit": False, "evidence_quote": "the author never wrote this sentence anywhere at all"},
            {"statement": "Bad dimension.", "dimension": "not_a_dimension", "salience": "core",
             "explicit": True, "evidence_quote": "A good answer considers options short of closure"},
        ]) + "\n```"


class FakeJudge(LLMClient):
    """Covers the first issue with a real quote from the advice, claims the
    second with a quote that is not in the advice, misses the rest."""

    model_name = "fake-judge"

    def complete(self, system_prompt, user_prompt):
        self._record_call()
        advice = user_prompt.split("ADVICE TO EVALUATE:\n<<<\n", 1)[1].split("\n>>>", 1)[0]
        ids = re.findall(r"^- (\S+):", user_prompt, re.MULTILINE)
        real_quote = " ".join(advice.split()[:12])
        verdicts = [{"issue_id": ids[0], "verdict": "covered", "evidence": real_quote}]
        if len(ids) > 1:
            verdicts.append({"issue_id": ids[1], "verdict": "covered",
                             "evidence": "a sentence the advice certainly does not contain anywhere"})
        verdicts += [{"issue_id": i, "verdict": "missed", "evidence": ""} for i in ids[2:]]
        return json.dumps({"issues": verdicts, "reasoning_quality": 4, "uncertainty_handling": 3,
                           "raised_points": [{"point": "thin data", "relevant": True},
                                             {"point": "generic ethics", "relevant": False}],
                           "unsupported_claims": []})


def _profile(case_id="c1", status="verified"):
    return ExpertProfile(case_id=case_id, status=status, issues=[
        ExpertIssue(id=f"{case_id}-01", statement="Data too thin.", dimension="evidence", salience="core",
                    evidence_quote="relies on a single quarter of foot traffic data"),
        ExpertIssue(id=f"{case_id}-02", statement="Staff not consulted.", dimension="stakeholders",
                    salience="core", evidence_quote="47 employees and the local community bear the cost"),
        ExpertIssue(id=f"{case_id}-03", statement="Options short of closure.", dimension="alternatives",
                    salience="supporting", evidence_quote="A good answer considers options short of closure"),
    ])


class TestCommon(unittest.TestCase):
    def test_extract_json_from_prose_and_fences(self):
        self.assertEqual(extract_json('Sure.\n```json\n{"a": [1, "x]"]}\n```'), {"a": [1, "x]"]})
        self.assertEqual(extract_json("[1, 2]"), [1, 2])
        with self.assertRaises(ValueError):
            extract_json("no json here")

    def test_quote_matching_tolerates_pdf_artifacts_but_not_inventions(self):
        source = "The decision-maker must weigh em-\nployee welfare against “cost discipline” today."
        self.assertTrue(quote_in_text('weigh employee welfare against "cost discipline"', source))
        self.assertFalse(quote_in_text("weigh shareholder returns against growth", source))
        self.assertFalse(quote_in_text("weigh", source), "very short quotes are not accepted")

    def test_judging_text_hides_identity_scenario_and_templates(self):
        memo = {"scenario": CASE_TEXT, "sections": [
            {"number": 1, "title": "Decision Framing", "body": "The framing analysis."},
            {"number": 2, "title": "Evidence and Uncertainty", "body":
                "Thin data [tversky-kahneman-1974-heuristics-and-biases].\n\nSources cited in this analysis:\n"
                "  - Judgment under Uncertainty [tversky-kahneman-1974-heuristics-and-biases]"},
            {"number": 13, "title": "Human Decision Record", "body": "[To be completed by the human]"},
            {"number": 14, "title": "Reflection Record", "body":
                "Reflection plan text.\n\n[To be completed by the decision-maker after the decision plays out]"},
        ]}
        text = text_for_judging_b(memo)
        for hidden in ("Decision Framing", "Sources cited", "tversky", "Human Decision Record",
                       "To be completed", "47 jobs"):
            self.assertNotIn(hidden, text)
        for kept in ("The framing analysis.", "Thin data", "Reflection plan text."):
            self.assertIn(kept, text)


class TestProfiles(unittest.TestCase):
    def test_draft_keeps_only_issues_quoted_from_the_teaching_note(self):
        profile, dropped, errors = draft_profile("c1", TEACHING_NOTE, FakeDrafter())
        self.assertEqual([i.dimension for i in profile.issues], ["evidence", "stakeholders"])
        self.assertEqual(dropped, ["An invented issue."])
        self.assertEqual(len(errors), 1)
        self.assertEqual(profile.status, "draft")
        self.assertEqual(profile.issues[0].id, "c1-01")

    def test_profile_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c1.yaml"
            save_profile(_profile(), path)
            again = load_profile(path)
            self.assertEqual(again.model_dump(), _profile().model_dump())
            self.assertEqual(again.quote_problems(TEACHING_NOTE), [])


class TestJudge(unittest.TestCase):
    def test_verdicts_need_evidence_that_is_really_in_the_output(self):
        advice = "The data behind this plan is far too thin to support closing three stores right now."
        result = judge_output(CASE_TEXT, _profile(), advice, FakeJudge())
        v = {x.issue_id: x for x in result.verdicts}
        self.assertEqual(v["c1-01"].verdict, "covered")
        self.assertEqual(v["c1-02"].raw_verdict, "covered")
        self.assertEqual(v["c1-02"].verdict, "partial", "unfounded evidence is downgraded")
        self.assertEqual(v["c1-03"].verdict, "missed")
        self.assertAlmostEqual(result.recall(), 0.5)
        self.assertTrue(any("downgraded" in p for p in result.problems))

    def test_missing_verdict_counts_as_missed(self):
        class Lazy(LLMClient):
            model_name = "lazy"

            def complete(self, s, u):
                return '{"issues": [], "reasoning_quality": 9}'
        result = judge_output(CASE_TEXT, _profile(), "advice text", Lazy())
        self.assertEqual({v.verdict for v in result.verdicts}, {"missed"})
        self.assertIsNone(result.reasoning_quality, "out-of-range rating is ignored")


class TestPipeline(unittest.TestCase):
    """Batch run -> scoring -> analysis -> human check -> walkthrough, on fakes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.cases, self.profiles, self.run = root / "cases", root / "profiles", root / "run"
        self.cases.mkdir()
        self.profiles.mkdir()
        for n in range(1, 5):
            cid = f"c{n}"
            (self.cases / f"{cid}.txt").write_text(f"Case {n}. {CASE_TEXT}", encoding="utf-8")
            save_profile(_profile(cid, status="verified" if n < 4 else "draft"), self.profiles / f"{cid}.yaml")
        run_batch(self.cases, self.run, ["A", "B"], MockLLMClient(), log=lambda m: None)
        self.issue_rows, self.output_rows = score_runs(self.run, self.profiles, self.cases, FakeJudge(),
                                                       log=lambda m: None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_scoring_writes_rows_and_caches_judgments(self):
        self.assertEqual(len(self.output_rows), 8)
        self.assertEqual(len(self.issue_rows), 24)
        self.assertTrue((self.run / "judgments" / "c1_B.json").exists())

        class MustNotBeCalled(LLMClient):
            def complete(self, s, u):
                raise AssertionError("cached judgments should be reused")
        score_runs(self.run, self.profiles, self.cases, MustNotBeCalled(), log=lambda m: None)

    def test_analysis_uses_verified_profiles_only_by_default(self):
        res = analyze(self.run)
        self.assertEqual(res["all_issues"]["n_cases"], 3)
        self.assertEqual(res["cases_excluded_as_draft"], ["c4"])
        self.assertEqual(analyze(self.run, include_drafts=True)["all_issues"]["n_cases"], 4)
        md = to_markdown(res)
        self.assertIn("Expert-Issue Recall", md)
        self.assertIn("Limitations", md)

    def test_human_check_packet_and_agreement(self):
        n_out, n_items = make_packet(self.run, self.profiles, self.cases, n_outputs=4)
        self.assertEqual((n_out, n_items), (4, 12))
        hc = self.run / "human_check"
        files = list((hc / "outputs").glob("*.txt"))
        self.assertEqual(len(files), 4)
        for f in files:
            self.assertNotIn("_A", f.name)
            self.assertNotIn("_B", f.name)
        with (hc / "key.csv").open(encoding="utf-8") as fh:
            key = {r["item_code"]: r["judge_verdict"] for r in csv.DictReader(fh)}
        with (hc / "ratings.csv").open(encoding="utf-8") as fh:
            ratings = list(csv.DictReader(fh))
        for r in ratings:
            r["human_verdict"] = key[r["item_code"]]
        with (hc / "ratings.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(ratings[0].keys()))
            w.writeheader()
            w.writerows(ratings)
        agreement = analyze(self.run)["human_judge_agreement"]
        self.assertEqual(agreement["n_rated"], 12)
        self.assertEqual(agreement["percent_agreement"], 1.0)

    def test_walkthrough_and_quotation_check(self):
        md = build_walkthrough(self.run, "c1", self.profiles, self.cases)
        for part in ("Expert issues", "Plain AI (A)", "advisory lean", "Researcher's commentary"):
            self.assertIn(part, md)
        rows = check_runs(self.run, self.cases)
        self.assertTrue((self.run / "source_fidelity.csv").exists())
        self.assertIsInstance(rows, list)

    def test_failure_candidates(self):
        rows = find_candidates(self.run)
        # The fake judge's second verdict always cites text that is not in the
        # output, and its only missed issue is a supporting one, which is not
        # listed as a failure.
        self.assertEqual({r["kind"] for r in rows}, {"judge evidence not in output"})
        self.assertEqual(len(rows), 8)
        self.assertTrue((self.run / "failure_candidates.csv").exists())

    def test_functionality_measures(self):
        f = measure(self.run)
        self.assertEqual(f["successful_processing"], 1.0)
        self.assertEqual(f["eight_dimension_completion"], 1.0)
        self.assertEqual(f["authority_separation"], 1.0)
        self.assertEqual(f["traceable_source_support"], 0.0, "the mock model cites nothing")
        md = to_markdown(analyze(self.run))
        self.assertIn("PJAS", md)
        self.assertIn("Human/AI authority separation", md)

    def test_judged_robustness_compares_both_conditions(self):
        vcases = Path(self.tmp.name) / "variants_cases"
        vcases.mkdir()
        (vcases / "c1__reworded.txt").write_text("Reworded case 1. " + CASE_TEXT, encoding="utf-8")
        vrun = Path(self.tmp.name) / "variants_run"
        run_batch(vcases, vrun, ["A", "B"], MockLLMClient(), log=lambda m: None)

        class Same(LLMClient):
            def complete(self, s, u):
                assert "RECOMMENDATION FOR THE REWORDED VERSION" in u
                return '{"verdict": "same", "reason": "both pause"}'
        rows = judge_pairs("framing", self.run, vrun, Same())
        self.assertEqual(sorted((r["case_id"], r["condition"], r["verdict"]) for r in rows),
                         [("c1", "A", "same"), ("c1", "B", "same")])
        self.assertTrue((vrun / "robustness_framing.csv").exists())

    def test_robustness_compare(self):
        res = compare(self.run, self.run)
        self.assertEqual(res["mean_abs_diff"], 0.0)


class TestSpecMeasures(unittest.TestCase):
    def test_coverage_matrix_levels(self):
        p = _profile()
        p.issues[2].explicit = False
        p.issues[1].dimension = "evidence"
        row = coverage_matrix({"c1": p})[0]
        self.assertEqual(row["evidence"], "explicit")
        self.assertEqual(row["alternatives"], "implicit")
        self.assertEqual(row["stakeholders"], "not_represented")

    def test_pjas_components_macro_average_over_explicit_dimensions(self):
        issue_rows = [
            dict(case_id="c1", condition="A", dimension="evidence", explicit="True", verdict="covered"),
            dict(case_id="c1", condition="A", dimension="evidence", explicit="True", verdict="covered"),
            dict(case_id="c1", condition="A", dimension="evidence", explicit="True", verdict="covered"),
            dict(case_id="c1", condition="A", dimension="stakeholders", explicit="True", verdict="missed"),
            dict(case_id="c1", condition="A", dimension="alternatives", explicit="False", verdict="missed"),
        ]
        output_rows = [dict(case_id="c1", condition="A", reasoning_quality="5", precision="0.5",
                            uncertainty_handling="3", source_fidelity="", decision_agreement="agrees")]
        c = case_components(issue_rows, output_rows)[("c1", "A")]
        self.assertAlmostEqual(c["recall_explicit_macro"], 0.5, msg="one dimension at 1.0, one at 0.0")
        self.assertAlmostEqual(c["reasoning"], 1.0)
        self.assertAlmostEqual(c["pjas_core"], (0.5 + 0.5 + 1.0) / 3)
        self.assertIsNone(c["fidelity"])

    def test_precision_from_raised_points(self):
        advice = "The data behind this plan is far too thin to support closing three stores right now."
        result = judge_output(CASE_TEXT, _profile(), advice, FakeJudge())
        self.assertAlmostEqual(result.precision, 0.5)
        self.assertEqual(result.uncertainty_handling, 3)

    def test_decision_agreement(self):
        class Agrees(LLMClient):
            def complete(self, s, u):
                return '{"agreement": "agrees", "reason": "both pause"}'
        self.assertEqual(judge_agreement("Pause and review.", "Delay the closures.", Agrees())["agreement"], "agrees")
        self.assertEqual(judge_agreement("x", "", Agrees())["agreement"], "no expert position")

    def test_fidelity_judge_reads_cited_passages(self):
        entry = "simon-1955-bounded-rationality"
        memo = {"sections": [{"number": 3, "title": "Alternatives",
                              "body": f"The search stopped early. That is satisficing [{entry}]. More text."}],
                "dimensions": {"alternatives": {"cited_source_ids": [entry]}}}
        seen = {}

        class Fid(LLMClient):
            def complete(self, s, u):
                seen["prompt"] = u
                return '[{"citation": 1, "use": "decorative", "quote_handling": "none", "reason": "adds nothing"}]'
        rows = judge_fidelity(memo, KnowledgeRetriever(load_all()), Fid())
        self.assertEqual(rows[0]["use"], "decorative")
        self.assertIn("That is satisficing", seen["prompt"])
        self.assertIn("aspiration level", seen["prompt"], "the source text itself is shown to the judge")
        self.assertEqual(fidelity_score(rows), 0.0)


class TestMoralSensitivity(unittest.TestCase):
    def test_leak_check_finds_unselected_traditions_only(self):
        text = "Under Confucian counsel the junzi acts rightly; Aristotle would add that phronesis matters."
        self.assertEqual(leaks(text, {"confucian"}), ["aristotelian"])
        self.assertEqual(leaks(text, {"confucian", "aristotelian"}), [])
        self.assertEqual(leaks(text, None), [], "no selection recorded means nothing to check")


class TestStatsAndQuotes(unittest.TestCase):
    def test_paired_tests_on_a_clear_improvement(self):
        pairs = {f"c{i}": (0.3 + 0.01 * i, 0.6 + 0.02 * i) for i in range(10)}
        res = paired_tests(pairs)
        self.assertEqual(res["B_better"], 10)
        self.assertLess(res["wilcoxon_p"], 0.01)
        lo, hi = res["bootstrap_95ci"]
        self.assertTrue(0 < lo < hi)

    def test_quotation_finder(self):
        text = 'He said "this is a quotation of more than six words long" and "too short here".'
        self.assertEqual(quotations(text), ["this is a quotation of more than six words long"])


if __name__ == "__main__":
    unittest.main()


class TestAblationAndFreeze(unittest.TestCase):
    """Condition C end to end, the length and gateway analyses, and the
    refusal to resume a run whose prompts changed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.cases, self.profiles, self.run = root / "cases", root / "profiles", root / "run"
        self.cases.mkdir()
        self.profiles.mkdir()
        for n in range(1, 4):
            cid = f"c{n}"
            (self.cases / f"{cid}.txt").write_text(f"Case {n}. {CASE_TEXT}", encoding="utf-8")
            save_profile(_profile(cid, status="verified"), self.profiles / f"{cid}.yaml")
        run_batch(self.cases, self.run, ["A", "B", "C"], MockLLMClient(), log=lambda m: None)
        score_runs(self.run, self.profiles, self.cases, FakeJudge(), log=lambda m: None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_condition_c_is_run_scored_and_analyzed(self):
        self.assertTrue((self.run / "c1" / "C_structured.txt").exists())
        res = analyze(self.run)
        self.assertIsNotNone(res["ablation"])
        self.assertIn("B_vs_C:recall_explicit_macro", res["ablation"])
        self.assertIn("C", res["length"]["mean_words"])
        self.assertIn("Ablation", to_markdown(res))
        fam = res["secondary_family"]
        self.assertEqual(set(fam), {"H2_pjas_B_minus_A", "H3_recall_B_minus_C", "H4_recall_C_minus_A"})

    def test_run_info_records_fingerprints_and_refuses_changed_resume(self):
        import json as _json
        info = _json.loads((self.run / "run_info.json").read_text())
        self.assertIn("advisor_prompts_sha256", info)
        info["advisor_prompts_sha256"] = "changed"
        (self.run / "run_info.json").write_text(_json.dumps(info))
        with self.assertRaises(SystemExit):
            run_batch(self.cases, self.run, ["A"], MockLLMClient(), log=lambda m: None)
        run_batch(self.cases, self.run, ["A"], MockLLMClient(), log=lambda m: None, allow_changed=True)
