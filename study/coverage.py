#!/usr/bin/env python3
"""Print and save the Case-Dimension Coverage Matrix (spec 6.3, 6.4).

    python -m study.coverage

Reads study/profiles/*.yaml and writes study/coverage_matrix.csv. A
dimension is explicit for a case if the profile has an explicit issue for
it, implicit if it has only implicit ones, and not represented otherwise.
The specification requires at least 8 explicit cases per dimension (10 or
more preferred); this prints which dimensions fall short.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from knowledge_base.schema import DIMENSION_VOCAB
from study.profiles import coverage_matrix, load_profiles

ROOT = Path(__file__).resolve().parent.parent
SHORT = {"explicit": "E", "implicit": "I", "not_represented": "-"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profiles", default=str(ROOT / "study" / "profiles"))
    parser.add_argument("--verified-only", action="store_true")
    args = parser.parse_args()
    rows = coverage_matrix(load_profiles(args.profiles, verified_only=args.verified_only))
    if not rows:
        print("No profiles found.")
        return 1
    dims = sorted(DIMENSION_VOCAB)
    with (Path(args.profiles).parent / "coverage_matrix.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["case_id"] + dims)
        w.writeheader()
        w.writerows(rows)
    print("case      " + " ".join(d[:6].ljust(6) for d in dims))
    for r in rows:
        print(f"{r['case_id']:<10}" + " ".join(SHORT[r[d]].ljust(6) for d in dims))
    print()
    for d in dims:
        n = sum(1 for r in rows if r[d] == "explicit")
        print(f"{d:<22} {n:3d} explicit cases  {'OK' if n >= 8 else 'BELOW THE MINIMUM OF 8'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
