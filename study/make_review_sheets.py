"""Write one Markdown review sheet per profile: each issue with its quote and the quote's context in
the teaching note, plus checkboxes. Needs only PyYAML.

    python -m study.make_review_sheets [--profiles study/profiles] [--notes cases_clean/teaching_notes]
"""
import argparse
import difflib
import re
from pathlib import Path

import yaml


def _flat(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def context(quote: str, note: str, width: int = 300) -> str:
    q, t = _flat(quote), _flat(note)
    i = t.find(q)
    if i < 0:
        m = difflib.SequenceMatcher(None, t, q, autojunk=False).find_longest_match(0, len(t), 0, len(q))
        i = m.a if m.size else -1
    if i < 0:
        return "(quote not found in the teaching note)"
    return "..." + t[max(0, i - width): i + len(q) + width] + "..."


def sheet(p: dict, note: str) -> str:
    cid = p["case_id"]
    out = [f"# Review sheet: case {cid}", "",
           f"Profile file: study/profiles/{cid}.yaml. Teaching note: cases_clean/teaching_notes/{cid}.txt.", "",
           f"Status: {p.get('status')}. Verified by: {p.get('verified_by')}.", "",
           "For each issue: does the quote support it, is it about the decision, is the dimension right, is it",
           "stated directly (explicit) or only implied, is it core? Make changes in the YAML file, not here.", "",
           f"Expert disposition: {p.get('expert_disposition') or '(none)'}", "",
           f"Disposition quote: \"{p.get('disposition_quote') or ''}\"", ""]
    for i in p["issues"]:
        out += [f"## {i['id']}  [{i['dimension']}, {i['salience']}, explicit={str(i['explicit']).lower()}]", "",
                i["statement"], "", f"Quote: \"{i['evidence_quote']}\"", "",
                f"In context: {context(i['evidence_quote'], note)}", "",
                "- [ ] supported  - [ ] about the decision  - [ ] dimension right  - [ ] explicit right  - [ ] salience right", ""]
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profiles", default="study/profiles")
    ap.add_argument("--notes", default="cases_clean/teaching_notes")
    ap.add_argument("--out", default="study/review_sheets")
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    n = 0
    for f in sorted(Path(a.profiles).glob("*.yaml")):
        p = yaml.safe_load(f.read_text(encoding="utf-8"))
        note = (Path(a.notes) / f"{p['case_id']}.txt").read_text(encoding="utf-8")
        (Path(a.out) / f"{p['case_id']}.md").write_text(sheet(p, note), encoding="utf-8")
        n += 1
    print(f"{n} review sheets written to {a.out}")


if __name__ == "__main__":
    main()
