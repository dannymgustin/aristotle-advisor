"""Reliability tools: judge retest, second judge, run-to-run stability."""
import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np

from advisor.llm_client import MockLLMClient
from run_batch import run_batch
from study.reliability import icc1, kappa, rejudge, stability, to_markdown
from study.score_runs import score_runs
from test_study import FakeJudge

ROOT = Path(__file__).resolve().parent.parent
DEV = ROOT / "cases_dev"


class TestReliability(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = Path(self.tmp.name) / "run"
        run_batch(DEV, self.run, ["A", "B"], MockLLMClient(), limit=3, log=lambda m: None)
        score_runs(self.run, DEV / "profiles", DEV, FakeJudge(), log=lambda m: None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_identical_judge_agrees_perfectly(self):
        res = rejudge(self.run, DEV, DEV / "profiles", FakeJudge(), "retest", log=lambda m: None)
        self.assertEqual(res["outputs"], 6)
        self.assertEqual(res["all"]["percent_agreement"], 1.0)
        self.assertIn("Cohen's kappa", to_markdown(res))
        self.assertTrue((self.run / "judgments_retest").exists())

    def test_stability_and_icc(self):
        res = stability([self.run, self.run])
        self.assertEqual(res["by_condition"]["A"]["mean_within_case_sd"], 0.0)
        self.assertIn("ICC", to_markdown(res))

    def test_icc_and_kappa_math(self):
        stable = np.array([[0.2, 0.2], [0.5, 0.5], [0.9, 0.9]])
        noisy = np.array([[0.2, 0.9], [0.9, 0.2], [0.5, 0.5]])
        self.assertAlmostEqual(icc1(stable), 1.0)
        self.assertLess(icc1(noisy), 0.0)
        k = kappa(["covered", "missed", "partial", "covered", "missed"],
                  ["covered", "missed", "partial", "covered", "missed"])
        self.assertAlmostEqual(k["cohens_kappa"], 1.0)


class TestCostEstimate(unittest.TestCase):
    def test_estimate_counts_thirteen_calls_for_b(self):
        from tools.estimate_cost import estimate
        rows = estimate(DEV, ["A", "B", "C"], "claude-sonnet-5-5", "claude-opus-5-5")
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[0]["B"]["calls"], 13)
        self.assertEqual(rows[0]["A"]["calls"], 1)
        self.assertGreater(rows[0]["B"]["run_usd"], rows[0]["A"]["run_usd"])


class TestRedundancy(unittest.TestCase):
    def test_identical_sections_score_one_distinct_score_lower(self):
        from study.redundancy import memo_similarity
        sec = lambda t, b: {"title": t, "body": b + "\n\nSources cited in this analysis:\n  - X [abc-def-ghi]"}
        memo = {"sections": [sec("Evidence and Uncertainty", "foot traffic data thin quarter"),
                             sec("Alternatives", "foot traffic data thin quarter"),
                             sec("Stakeholders", "employees community suppliers wages")]}
        sims = memo_similarity(memo)
        self.assertAlmostEqual(sims[("Evidence and Uncertainty", "Alternatives")], 1.0)
        self.assertLess(sims[("Evidence and Uncertainty", "Stakeholders")], 0.5)


class TestCompareRuns(unittest.TestCase):
    def test_compare_same_run_shows_no_change(self):
        tmp = tempfile.TemporaryDirectory()
        run = Path(tmp.name) / "run"
        run_batch(DEV, run, ["B"], MockLLMClient(), limit=2, log=lambda m: None)
        score_runs(run, DEV / "profiles", DEV, FakeJudge(), log=lambda m: None)
        from study.compare_runs import summarize, to_markdown
        s = summarize(run, "B")
        md = to_markdown(s, s, "v1", "v2")
        self.assertIn("+0.000", md)
        tmp.cleanup()


class TestWithheld(unittest.TestCase):
    def test_withheld_mode_judges_each_condition(self):
        import json as _json
        from advisor.llm_client import LLMClient
        from study.robustness import judge_pairs

        class Notices(LLMClient):
            model_name = "fake"

            def complete(self, s, u):
                self._record_call()
                assert "One fact was removed" in u
                return _json.dumps({"verdict": "notices_gap", "reason": "asks for the figure"})
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        vcases = root / "cases_withheld"
        vcases.mkdir()
        src = (DEV / "dev03_erp_overrun.txt").read_text()
        (vcases / "dev03_erp_overrun__withheld.txt").write_text(src.replace("$1.5 million", "more money"))
        (vcases / "dev03_erp_overrun__withheld.change.md").write_text("Removed fact: $1.5 million")
        run_batch(vcases, root / "withheld1", ["A", "B"], MockLLMClient(), log=lambda m: None)
        rows = judge_pairs("withheld", root / "orig", root / "withheld1", Notices(), vcases)
        self.assertEqual({r["condition"] for r in rows}, {"A", "B"})
        self.assertTrue(all(r["verdict"] == "notices_gap" for r in rows))
        tmp.cleanup()


class TestConditionCBudget(unittest.TestCase):
    def test_c_gets_a_larger_output_cap_and_restores_it(self):
        from advisor.structured_baseline import StructuredBaselineAdvisor

        class Capped(MockLLMClient):
            _max_tokens = 8000
            seen = None

            def complete(self, s, u):
                Capped.seen = self._max_tokens
                return super().complete(s, u)
        llm = Capped()
        StructuredBaselineAdvisor(llm).advise("A decision.")
        self.assertEqual(Capped.seen, 20000)
        self.assertEqual(llm._max_tokens, 8000)


class TestRepeatRuns(unittest.TestCase):
    def test_two_identical_runs_average_to_the_same_result(self):
        from study.analyze import analyze
        tmp = tempfile.TemporaryDirectory()
        run = Path(tmp.name) / "run"
        run_batch(DEV, run, ["A", "B"], MockLLMClient(), limit=3, log=lambda m: None)
        score_runs(run, DEV / "profiles", DEV, FakeJudge(), log=lambda m: None)
        one = analyze(run, include_drafts=True)
        two = analyze(run, include_drafts=True, extra_runs=[run])
        self.assertAlmostEqual(one["primary_explicit_recall_macro"]["mean_B"], two["primary_explicit_recall_macro"]["mean_B"])
        self.assertAlmostEqual(one["pjas_core"]["mean_A"], two["pjas_core"]["mean_A"])
        tmp.cleanup()
