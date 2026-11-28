#!/usr/bin/env python3
"""Turn downloaded case PDFs into the files the study needs.

For each PDF in cases/pdfs/ this writes:
    cases/<id>.txt                  the case narrative only (what the advisor sees)
    cases/teaching_notes/<id>.txt   everything from the teaching note onward
                                    (what the expert profile is built from)
and prints a review list.

Usage, from the aristotle_advisor folder:
    python cases/prepare_cases.py

THE SPLIT IS AUTOMATIC AND MUST BE CHECKED BY A PERSON. It looks for the
first heading that starts the questions or teaching note. Journals word
these headings differently, so for every case open the two output files and
confirm that (1) no teaching-note text or suggested answer is left in the
narrative, and (2) no part of the story was cut off into the teaching note.
Cases where no heading was found are not written to cases/ at all.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Headings that end the narrative. Matched at the start of a line, case-insensitive.
CUT_HEADINGS = [
    r"teaching\s+notes?",
    r"teacher'?s?\s+notes?",
    r"answers\s+and\s+teacher'?s\s+notes?",
    r"instructors?'?\s*(?:manual|notes?|guide)",
    r"notes?\s+(?:to|for)\s+(?:the\s+)?instructors?",
    r"suggested\s+(?:answers|responses|solutions)",
    r"(?:case\s+|discussion\s+|review\s+)?questions?(?:\s+for\s+discussion)?",
    r"assignment\s+questions",
]
CUT_RE = re.compile(r"^[ \t]*(?:[IVX]+\.|\d+\.)?[ \t]*(?:" + "|".join(CUT_HEADINGS) + r")[ \t]*:?[ \t]*$",
                    re.IGNORECASE | re.MULTILINE)
REFERENCES_RE = re.compile(r"^[ \t]*(?:references|bibliography|works\s+cited)[ \t]*:?[ \t]*$",
                           re.IGNORECASE | re.MULTILINE)
FOOTER_RE = re.compile(r"^.*(?:Journal of Business Cases and Applications|Copyright statement|"
                       r"jo\.aabri\.com|Page \d+).*$", re.IGNORECASE | re.MULTILINE)


def split_case_text(text: str):
    """Return (narrative, teaching_part, warnings).

    narrative is everything before the first cut heading, with page
    footers and any reference list removed. teaching_part is the cut
    heading and everything after it. If no cut heading is found the
    narrative is empty and a warning says so, so the case is never fed to
    the advisor with its teaching note still attached.
    """
    warnings = []
    match = CUT_RE.search(text)
    if not match:
        return "", text, ["no questions or teaching-note heading found; split by hand"]
    narrative, teaching = text[:match.start()], text[match.start():]
    refs = REFERENCES_RE.search(narrative)
    if refs:
        narrative = narrative[:refs.start()]
    narrative = FOOTER_RE.sub("", narrative)
    narrative = re.sub(r"\n{3,}", "\n\n", narrative).strip()

    words = len(narrative.split())
    if words < 400:
        warnings.append(f"narrative is only {words} words; the cut may be too early")
    if words > 0 and len(teaching.split()) < 150:
        warnings.append("teaching part is very short; the teaching note may be missing or in the narrative")
    if re.search(r"teaching\s+note|suggested\s+answer|instructor", narrative, re.IGNORECASE):
        warnings.append("narrative mentions a teaching note or instructor; check nothing leaked")
    return narrative, teaching.strip(), warnings


def pdf_to_text(path: Path) -> str:
    try:
        return subprocess.run(["pdftotext", "-layout", str(path), "-"], check=True,
                              capture_output=True, text=True).stdout
    except (FileNotFoundError, subprocess.CalledProcessError):
        from pypdf import PdfReader  # fallback when pdftotext is not installed
        return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)


def main() -> int:
    pdf_dir = HERE / "pdfs"
    notes_dir = HERE / "teaching_notes"
    notes_dir.mkdir(exist_ok=True)
    pdfs = sorted(pdf_dir.glob("*.pdf"))
    if not pdfs:
        print("No PDFs in cases/pdfs/. Run cases/download_shortlist.sh first.")
        return 1
    review = []
    for pdf in pdfs:
        narrative, teaching, warnings = split_case_text(pdf_to_text(pdf))
        (notes_dir / f"{pdf.stem}.txt").write_text(teaching, encoding="utf-8")
        if narrative:
            (HERE / f"{pdf.stem}.txt").write_text(narrative + "\n", encoding="utf-8")
        status = "NOT WRITTEN" if not narrative else f"{len(narrative.split())} words"
        print(f"{pdf.stem}: {status}" + "".join(f"\n    ! {w}" for w in warnings))
        if warnings:
            review.append(pdf.stem)
    print(f"\n{len(pdfs)} PDFs processed. Check EVERY case by hand; these need the closest look: "
          + (", ".join(review) if review else "none flagged"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
