"""Second-pass case cleaning (cases/clean_cases.py)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cases"))
from clean_cases import clean, drop_meta_sentences, strip_running_headers  # noqa: E402

CASE = """Journal of Business Cases and Applications Volume 31

A pharmacy case, Page 1
ABSTRACT
This case highlights the demotivating effects of the plan.
Keywords: pay, motivation
CASE RATIONALE
Students should apply expectancy theory.
INTRODUCTION
This case study focuses on a pharmacy. Rx+ has long wait times.
In the case of Rx+, each technician works alone. He said this had been the case for months.
A pharmacy case, Page 2
Leadership must decide what to do.
ANSWERS/TEACHER’S NOTES
"""


class TestCleanCases(unittest.TestCase):
    def test_front_matter_framing_and_answers_heading_are_removed(self):
        import clean_cases
        clean_cases.CUT_AT["t1"] = "ANSWERS/TEACHER"
        text, notes, actions = clean("t1", CASE, "Questions 1. What?")
        self.assertNotIn("ABSTRACT", text)
        self.assertNotIn("expectancy theory", text)
        self.assertNotIn("This case study focuses", text)
        self.assertNotIn("TEACHER", text)
        self.assertNotIn("Page 2", text)
        self.assertIn("Rx+ has long wait times.", text)
        self.assertIn("In the case of Rx+, each technician works alone.", text)
        self.assertIn("had been the case for months", text)
        self.assertIn("expectancy theory", notes)  # nothing the expert wrote is lost

    def test_colon_lead_in_keeps_the_list(self):
        kept, dropped = drop_meta_sentences("Here are the six characters in this case: Grace is the COO.", [])
        self.assertEqual(kept, "Grace is the COO.")

    def test_running_head_inside_a_sentence(self):
        t = "Mike faces, Page 2\nHis uncle said that a US Mike faces, Page - 4 court ruled."
        self.assertNotIn("Page", strip_running_headers(t))


if __name__ == "__main__":
    unittest.main()
