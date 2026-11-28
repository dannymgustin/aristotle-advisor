"""Loads and validates every YAML source pack into KnowledgeEntry objects.

Design intent: this is the single choke point where a malformed or
dishonest entry gets caught before it can reach a dimension module or the
retriever. If a YAML file has a quotation with no source_url, or a
dimension tag outside the fixed vocabulary, this should fail loudly at
load time -- not surface later as a mysteriously empty retrieval result or,
worse, an uncited quotation in a generated memorandum.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import yaml
from pydantic import ValidationError

from knowledge_base.schema import KnowledgeEntry

SOURCES_DIR = Path(__file__).parent / "sources"


class KnowledgeBaseLoadError(Exception):
    """Raised when one or more YAML source files fail validation."""


def load_all(sources_dir: Path = SOURCES_DIR) -> List[KnowledgeEntry]:
    """Load and validate every *.yaml file in sources_dir.

    Returns a flat list of validated KnowledgeEntry objects. Raises
    KnowledgeBaseLoadError with every file's errors collected together
    (not just the first one) so a bad build-out surfaces its full scope
    in one pass rather than one frustrating fix-and-rerun cycle at a time.
    """
    if not sources_dir.exists():
        raise KnowledgeBaseLoadError(f"sources directory not found: {sources_dir}")

    entries: List[KnowledgeEntry] = []
    errors: List[str] = []
    seen_ids: Dict[str, str] = {}

    for yaml_path in sorted(sources_dir.glob("*.yaml")):
        try:
            raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"{yaml_path.name}: YAML parse error: {exc}")
            continue

        if raw is None:
            continue
        if not isinstance(raw, list):
            errors.append(f"{yaml_path.name}: expected a top-level YAML list, got {type(raw).__name__}")
            continue

        for i, record in enumerate(raw):
            try:
                entry = KnowledgeEntry(**record)
            except ValidationError as exc:
                entry_id = record.get("id", f"<entry index {i}, no id>") if isinstance(record, dict) else f"<entry index {i}>"
                errors.append(f"{yaml_path.name}: entry '{entry_id}': {exc}")
                continue

            if entry.id in seen_ids:
                errors.append(
                    f"{yaml_path.name}: duplicate id '{entry.id}' "
                    f"(first seen in {seen_ids[entry.id]})"
                )
                continue

            seen_ids[entry.id] = yaml_path.name
            entries.append(entry)

    if errors:
        raise KnowledgeBaseLoadError(
            f"{len(errors)} error(s) loading knowledge base:\n" + "\n".join(f"  - {e}" for e in errors)
        )

    return entries


def load_by_tradition(sources_dir: Path = SOURCES_DIR) -> Dict[str, List[KnowledgeEntry]]:
    """Convenience grouping, useful for printing a coverage summary."""
    by_tradition: Dict[str, List[KnowledgeEntry]] = {}
    for entry in load_all(sources_dir):
        by_tradition.setdefault(entry.tradition, []).append(entry)
    return by_tradition


if __name__ == "__main__":
    entries = load_all()
    print(f"Loaded {len(entries)} validated knowledge entries.")
    by_trad = load_by_tradition()
    for trad in sorted(by_trad):
        print(f"  {trad}: {len(by_trad[trad])} entries")
