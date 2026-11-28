"""Runtime integrity checks on every memorandum.

The specification requires the advisor to distinguish quotation,
paraphrase, interpretation and system inference, and never to fabricate a
quotation. Prompts ask for that, but a prompt is a request, not a
guarantee. These checks run on every memorandum, cost nothing (no model
call), and report what they find in the memorandum itself and in its saved
JSON, so a reader and the validation study can both see them.

Checks:
  1. Quotation check: every passage in quotation marks (four words or more)
     must appear in the case text or in the reference material that step
     was given. A miss is either a misquotation or a quotation from memory.
  2. Figure check: numbers with a currency sign, a percent sign, or three
     or more digits must appear somewhere in the case or the material that
     step was given. A miss may be the advisor's own arithmetic, which is
     fine if correct, or an invented figure, which is not; either way a
     human should look.
  3. Citation check: bracketed source ids that were never offered to that
     step (an invented or remembered citation).
  4. Authority check (Advisory Lean only): phrasing that instructs rather
     than advises, which would undercut the governing principle that the
     advisor illuminates and the accountable person decides (RQ5).

These are screening heuristics with known limits: a paraphrase placed in
quotation marks by the source itself, numbers written as words, and
directive phrasing in an unusual form are not caught, and some flags will
be false alarms. They are reported as flags for a human, never used to
rewrite the advice.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, Iterable, List


def normalize(text: str) -> str:
    """Lowercase, unify quotes and dashes, undo PDF line-break hyphenation,
    and collapse whitespace, so a quote can be matched against the source."""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = re.sub(r"[‐-―]", "-", text)
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def quote_in_text(quote: str, text: str, threshold: float = 0.9) -> bool:
    """True if the quote appears in the text, allowing small differences
    (PDF extraction artifacts). Requires a contiguous match covering at
    least `threshold` of the quote's characters."""
    q, t = normalize(quote).strip(' "\''), normalize(text)
    if len(q) < 12:
        return False
    if q in t:
        return True
    matcher = difflib.SequenceMatcher(None, t, q, autojunk=False)
    block = matcher.find_longest_match(0, len(t), 0, len(q))
    return block.size >= threshold * len(q)


_ID_RE = re.compile(r"\[([a-z][a-z0-9]*(?:-[a-z0-9]+){2,})\]")
_OPEN, _CLOSE = "\u201c", "\u201d"


def _quoted_spans(text: str) -> List[str]:
    """Every passage between a matching pair of double quotation marks.

    Pairs are found by walking the marks in order, so a short quoted word
    ("true") is consumed as its own pair and cannot shift the pairing of
    every later quotation. That shift was the main source of false alarms
    in the first live run (2026-11-25). Curly marks pair by direction;
    straight marks alternate open and close.
    """
    spans, start, opener = [], None, None
    for i, ch in enumerate(text):
        if ch not in ('"', _OPEN, _CLOSE):
            continue
        if start is None:
            if ch == _CLOSE:
                continue  # a stray closing mark cannot open a quotation
            start, opener = i, ch
        elif (opener == '"' and ch == '"') or (opener == _OPEN and ch == _CLOSE):
            spans.append(text[start + 1:i])
            start = None
        elif ch == _OPEN:
            start, opener = i, ch  # an unclosed mark: restart at the new opener
    return spans


def extract_quotes(text: str, min_words: int = 4) -> List[str]:
    """Passages in double quotation marks with at least min_words words.
    Shorter quoted phrases are usually terms ("satisficing"), not citations.
    Spans over 600 characters are ignored as unbalanced marks, not quotes."""
    quotes = []
    for q in _quoted_spans(text):
        q = q.strip()
        if len(q.split()) >= min_words and len(q) <= 600:
            quotes.append(q)
    return quotes


def unmatched_quotes(text: str, sources: Iterable[str]) -> List[str]:
    pool = "\n".join(sources)
    return [q for q in extract_quotes(text) if not quote_in_text(q, pool)]


_FIGURE_RE = re.compile(r"(?<![\w.])(\$\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?%|\d[\d,]*(?:\.\d+)?)(?![\w])")


def _figure_value(token: str) -> str:
    v = token.replace("$", "").replace("%", "").replace(",", "").strip()
    if "." in v:
        v = v.rstrip("0").rstrip(".")
    return v


def _is_notable(token: str) -> bool:
    if "$" in token or "%" in token:
        return True
    digits = re.sub(r"\D", "", token)
    return len(digits) >= 3 or "." in token


def unmatched_figures(text: str, sources: Iterable[str]) -> List[str]:
    """Notable figures in text whose value appears nowhere in the sources.
    "15 percent" in the output matches "15%" in the case, because only the
    numeric value is compared."""
    pool_values = {_figure_value(t.rstrip(",")) for t in _FIGURE_RE.findall("\n".join(sources))}
    text = _ID_RE.sub(" ", text)  # years inside source ids are not figures
    misses = []
    for token in _FIGURE_RE.findall(text):
        token = token.strip().rstrip(",")
        if _is_notable(token) and _figure_value(token) not in pool_values and token not in misses:
            misses.append(token)
    return misses


def unknown_ids(text: str, offered_ids: Iterable[str]) -> List[str]:
    offered = set(offered_ids)
    return sorted({m for m in _ID_RE.findall(text) if m not in offered})


_DIRECTIVE_PATTERNS = [
    r"\byou (?:must|have to|need to)\b",
    r"\bthe (?:right|correct|only) (?:decision|choice|course|option) is\b",
    r"\bthere is no (?:real )?alternative\b",
    r"\bi have decided\b",
    r"\bthe decision is (?:to|that)\b",
    r"\bdo not hesitate\b",
]
_DIRECTIVE_RE = re.compile("|".join(_DIRECTIVE_PATTERNS), re.IGNORECASE)


def directive_phrases(text: str) -> List[str]:
    return sorted({m.group(0).lower() for m in _DIRECTIVE_RE.finditer(text)})


@dataclass
class SectionFindings:
    unmatched_quotes: List[str] = field(default_factory=list)
    unmatched_figures: List[str] = field(default_factory=list)
    unknown_ids: List[str] = field(default_factory=list)
    directive_phrases: List[str] = field(default_factory=list)

    def empty(self) -> bool:
        return not (self.unmatched_quotes or self.unmatched_figures or self.unknown_ids or self.directive_phrases)

    def to_dict(self) -> Dict[str, List[str]]:
        return {
            "unmatched_quotes": self.unmatched_quotes,
            "unmatched_figures": self.unmatched_figures,
            "unknown_ids": self.unknown_ids,
            "directive_phrases": self.directive_phrases,
        }


def check_section(text: str, sources: Iterable[str], offered_ids: Iterable[str], check_authority: bool = False) -> SectionFindings:
    sources = list(sources)
    return SectionFindings(
        unmatched_quotes=unmatched_quotes(text, sources),
        unmatched_figures=unmatched_figures(text, sources),
        unknown_ids=unknown_ids(text, offered_ids),
        directive_phrases=directive_phrases(text) if check_authority else [],
    )


def describe(label: str, f: SectionFindings) -> List[str]:
    """Human-readable flag lines for one section."""
    lines = []
    for q in f.unmatched_quotes:
        short = q if len(q) <= 90 else q[:87] + "..."
        if len(q.split()) >= 8:
            lines.append(f'{label}: quotation not found in the case or the sources it was given: "{short}"')
        else:
            lines.append(f'{label}: short quoted phrase not found in the case or sources '
                         f'(a misquotation, or the advisor\'s own words in quotation marks): "{short}"')
    if f.unmatched_figures:
        lines.append(
            f"{label}: figures not found in the case or its sources (check whether they are the "
            f"advisor's own calculations): {', '.join(f.unmatched_figures)}"
        )
    if f.unknown_ids:
        lines.append(f"{label}: cited source id(s) that were not offered: {', '.join(f.unknown_ids)}")
    if f.directive_phrases:
        lines.append(f"{label}: instructs rather than advises ({'; '.join(f.directive_phrases)})")
    return lines
