"""Tests for splitting a case into the narrative the advisor sees and the
teaching note it must never see."""
import importlib.util
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "prepare_cases", Path(__file__).resolve().parent.parent / "cases" / "prepare_cases.py")
prepare_cases = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prepare_cases)
split_case_text = prepare_cases.split_case_text

STORY = " ".join(["Grace reviewed the delivery numbers again before the meeting."] * 80)
NOTE = " ".join(["The instructor should steer students toward the stakeholder conflict."] * 30)


class TestSplitCaseText(unittest.TestCase):
    def test_cuts_at_teaching_note_heading(self):
        narrative, teaching, warnings = split_case_text(f"{STORY}\n\nTEACHING NOTES\n\n{NOTE}")
        self.assertNotIn("instructor should", narrative)
        self.assertTrue(teaching.startswith("TEACHING NOTES"))
        self.assertEqual(warnings, [])

    def test_cuts_at_discussion_questions_before_the_note(self):
        text = f"{STORY}\n\nDiscussion Questions\n1. What should Grace do?\n\nTeaching Note\n{NOTE}"
        narrative, teaching, _ = split_case_text(text)
        self.assertNotIn("What should Grace do", narrative)
        self.assertIn("Teaching Note", teaching)

    def test_handles_other_heading_wordings(self):
        for heading in ("Answers and Teacher's Notes", "Instructors' Manual", "Suggested Answers",
                        "III. Teaching Notes", "Case Questions:"):
            with self.subTest(heading=heading):
                narrative, _, _ = split_case_text(f"{STORY}\n{heading}\n{NOTE}")
                self.assertNotIn("instructor should", narrative)

    def test_no_heading_means_no_narrative_is_produced(self):
        narrative, teaching, warnings = split_case_text(STORY + " " + NOTE)
        self.assertEqual(narrative, "")
        self.assertIn("split by hand", warnings[0])

    def test_heading_words_inside_a_sentence_do_not_trigger_a_cut(self):
        text = f"{STORY}\nShe had questions for the board about the teaching notes budget.\n{STORY}\nTeaching Notes\n{NOTE}"
        narrative, _, _ = split_case_text(text)
        self.assertIn("questions for the board", narrative)

    def test_reference_list_is_dropped_from_the_narrative(self):
        narrative, _, _ = split_case_text(f"{STORY}\nReferences\nSmith, J. (2020). A book.\nTeaching Notes\n{NOTE}")
        self.assertNotIn("Smith, J.", narrative)

    def test_warns_when_the_narrative_mentions_a_teaching_note(self):
        text = f"{STORY} A teaching note is available from the author.\nTeaching Notes\n{NOTE}"
        _, _, warnings = split_case_text(text)
        self.assertTrue(any("leaked" in w for w in warnings))

    def test_warns_when_the_cut_comes_too_early(self):
        _, _, warnings = split_case_text(f"Short intro.\nQuestions\n{STORY}")
        self.assertTrue(any("too early" in w for w in warnings))


class TestShortlistFile(unittest.TestCase):
    def test_shortlist_ids_and_urls_agree(self):
        import csv
        path = Path(__file__).resolve().parent.parent / "cases" / "shortlist.csv"
        with path.open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertGreater(len(rows), 0)
        self.assertEqual(len({r["id"] for r in rows}), len(rows), "duplicate case ids")
        for r in rows:
            self.assertTrue(r["url"].endswith(f"/{r['id']}.pdf"), r["id"])


if __name__ == "__main__":
    unittest.main()
