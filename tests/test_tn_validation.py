"""The teaching-note ground truth is cut verbatim at the given lines (study/tn_validation.py)."""
import tempfile
import unittest
from pathlib import Path

import study.tn_validation as tv


class CutTests(unittest.TestCase):
    def test_units_are_verbatim_contiguous_and_drop_page_headers(self):
        note = "\n".join(["Learning objectives", "1. Why? ", "The author says A.",
                          "Journal of Business Cases and Applications   Volume 26", "My Case, Page 7",
                          "More of A.", "2. How? \x0c", "The author says B.", "REFERENCES", "Smith (2020)."])
        d = Path(tempfile.mkdtemp())
        (d / "999.txt").write_text(note, encoding="utf-8")
        old = tv.NOTES, dict(tv.SPEC)
        tv.NOTES, tv.SPEC["999"] = d, ([2, 7], 9)
        try:
            units, _ = tv.cut("999")
        finally:
            tv.NOTES = old[0]
            tv.SPEC.clear()
            tv.SPEC.update(old[1])
        self.assertEqual([u.id for u in units], ["999-T01", "999-T02"])
        self.assertEqual(units[0].text, "1. Why? The author says A. More of A.")
        self.assertEqual(units[1].text, "2. How? The author says B.")
        self.assertEqual((units[0].first_line, units[0].last_line, units[1].last_line), (2, 6, 8))

    def test_spec_starts_are_increasing_and_before_the_end(self):
        for cid, (starts, end) in tv.SPEC.items():
            self.assertEqual(starts, sorted(starts), cid)
            self.assertLess(starts[-1], end, cid)


if __name__ == "__main__":
    unittest.main()
