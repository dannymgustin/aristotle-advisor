"""Tests for the human-coded final validation (study/sme_validation.py)."""
import csv
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

import study.sme_validation as sv


def make_workbook(path: Path):
    wb = Workbook()
    a = wb.active
    a.title = "About you"
    a["A1"], a["B1"] = "Your name", "Pat Example"
    a["A3"], a["B3"] = "Area of business expertise", "Operations"
    ws = wb.create_sheet("1. Case 213358")
    ws["A6"] = "Leadership should relax the wait-time target and add staff."
    rows = [("Targets reward speed over accuracy.", "Evidence", "Core", "Stated", "p. 3"),
            ("Staff burnout affects patients.", "Stakeholders", "Supporting", "Implied", ""),
            ("Bad label", "Not a dimension", "Core", "Stated", "p. 1")]
    for k, row in enumerate(rows):
        for j, v in enumerate(row):
            ws.cell(10 + k, 2 + j, v)
    ws2 = wb.create_sheet("2. Case 233629")
    ws2["A6"] = "No position"
    ws2.cell(10, 2, "ROI hides the ESG risk.")
    ws2.cell(10, 3, "AI and analytics")
    wb.save(path)


class SMEValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._old = sv.PROFILES, sv.RUNS
        sv.PROFILES, sv.RUNS = self.tmp / "profiles_sme", self.tmp / "runs_sme"

    def tearDown(self):
        sv.PROFILES, sv.RUNS = self._old

    def test_read_workbook_maps_dimensions_and_skips_bad_rows(self):
        p = self.tmp / "pat.xlsx"
        make_workbook(p)
        info, cases, problems = sv.read_workbook(p)
        self.assertEqual(info["Your name"], "Pat Example")
        self.assertEqual(len(cases["213358"]["issues"]), 2)
        first, second = cases["213358"]["issues"]
        self.assertEqual((first["dimension"], first["salience"], first["explicit"]), ("evidence", "core", True))
        self.assertEqual((second["dimension"], second["salience"], second["explicit"]),
                         ("stakeholders", "supporting", False))
        self.assertEqual(cases["233629"]["issues"][0]["dimension"], "ai_analytics_audit")
        self.assertEqual(cases["233629"]["disposition"], "")
        self.assertEqual(len(problems), 1)

    def test_import_writes_loadable_profiles(self):
        from study.profiles import load_profiles
        p = self.tmp / "pat.xlsx"
        make_workbook(p)
        sv.cmd_import([str(p)])
        profiles = load_profiles(sv.PROFILES / "pat_example")
        self.assertEqual(sorted(profiles), ["213358", "233629"])
        self.assertEqual(profiles["213358"].issues[0].id, "213358-H01")
        self.assertEqual(profiles["213358"].status, "verified")

    def test_macro_recall_pools_runs_and_averages_dimensions(self):
        rows = [dict(case_id="1", condition="A", dimension="evidence", explicit="True", verdict="covered"),
                dict(case_id="1", condition="A", dimension="evidence", explicit="True", verdict="missed"),
                dict(case_id="1", condition="A", dimension="stakeholders", explicit="False", verdict="partial")]
        rec = sv.macro_recall(rows)
        self.assertAlmostEqual(rec[("1", "A")], (0.5 + 0.5) / 2)
        self.assertAlmostEqual(sv.macro_recall(rows, stated_only=True)[("1", "A")], 0.5)

    def test_analyze_end_to_end_on_fake_scores(self):
        from study.profiles import save_profile, ExpertProfile, ExpertIssue
        coder = sv.PROFILES / "pat"
        coder.mkdir(parents=True)
        for cid in ("10", "11", "12"):
            save_profile(ExpertProfile(case_id=cid, status="verified", issues=[
                ExpertIssue(id=f"{cid}-H01", statement="x", dimension="evidence", evidence_quote="p")]),
                coder / f"{cid}.yaml")
            run = sv.RUNS / "pat" / "r1"
            run.mkdir(parents=True, exist_ok=True)
        with (run / "issue_scores.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["case_id", "condition", "dimension", "explicit", "verdict", "profile_status"])
            w.writeheader()
            for cid, (a, b, c) in {"10": ("missed", "covered", "partial"), "11": ("partial", "covered", "covered"),
                                   "12": ("covered", "partial", "covered")}.items():
                for cond, v in zip("ABC", (a, b, c)):
                    w.writerow(dict(case_id=cid, condition=cond, dimension="evidence", explicit="True", verdict=v,
                                    profile_status="verified"))
        old = sv.STUDY_RUNS
        sv.STUDY_RUNS = []
        try:
            self.assertEqual(sv.cmd_analyze(), 0)
        finally:
            sv.STUDY_RUNS = old
        text = (sv.RUNS / "results.md").read_text()
        self.assertIn("B minus A", text)
        self.assertIn("| 10 | 0.000 | 1.000 | 0.500 |", text)


if __name__ == "__main__":
    unittest.main()


class ReviewImportTests(unittest.TestCase):
    def test_review_workbook_keeps_edits_removes_and_adds(self):
        from study.profiles import ExpertIssue, ExpertProfile
        draft = ExpertProfile(case_id="213358", status="verified", expert_disposition="Draft view.", issues=[
            ExpertIssue(id="213358-01", statement="Issue one.", dimension="evidence", evidence_quote="q1"),
            ExpertIssue(id="213358-02", statement="Issue two.", dimension="bias_audit", evidence_quote="q2"),
            ExpertIssue(id="213358-03", statement="Issue three.", dimension="stakeholders", salience="supporting",
                        evidence_quote="q3")])
        wb = Workbook()
        ws = wb.active
        ws.title = "1. Case 213358"
        ws["G5"], ws["H5"] = "Edit", "Corrected view."
        rows = [("Issue one.", "Keep", None, None, None), ("Issue two.", "Edit", "Better wording.", "AI and analytics", "Supporting"),
                ("Issue three.", "Remove", None, None, None)]
        for k, (text, verdict, corr, dim, pr) in enumerate(rows):
            r = 8 + k
            ws.cell(r, 2, text), ws.cell(r, 7, verdict), ws.cell(r, 8, corr), ws.cell(r, 9, dim), ws.cell(r, 10, pr)
        ws.cell(13, 2, "Missing issue")
        ws.cell(14, 2, "A missing issue."), ws.cell(14, 3, "Moral obligations"), ws.cell(14, 4, "Core"), ws.cell(14, 5, "Implied")
        path = Path(tempfile.mkdtemp()) / "reviewer_1.xlsx"
        wb.save(path)
        cases, problems = sv.read_review_workbook(path, {"213358": draft})
        c = cases["213358"]
        self.assertEqual(problems, [])
        self.assertEqual(c["counts"], {"keep": 1, "edit": 1, "remove": 1, "unreviewed": 0, "added": 1})
        self.assertEqual(c["disposition"], "Corrected view.")
        got = {i["id"]: i for i in c["issues"]}
        self.assertEqual(sorted(got), ["213358-01", "213358-02", "213358-R01"])
        self.assertEqual((got["213358-02"]["statement"], got["213358-02"]["dimension"], got["213358-02"]["salience"]),
                         ("Better wording.", "ai_analytics_audit", "supporting"))
        self.assertEqual((got["213358-R01"]["dimension"], got["213358-R01"]["explicit"]), ("moral_wisdom_counsel", False))
