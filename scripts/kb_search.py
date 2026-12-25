"""Recherche en ligne de commande dans la base de connaissances.

    python scripts/kb_search.py "brake fluid leak" --role public -k 5
    python scripts/kb_search.py "air bag inflator" --role ingenierie --domain retenue
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from akl.config import DB_PATH  # noqa: E402
from akl.kb import ROLE_CLEARANCE, KnowledgeBase  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Recherche dans marts.kb_passages")
    parser.add_argument("query")
    parser.add_argument("--role", default="public", choices=sorted(ROLE_CLEARANCE))
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--domain", action="append", help="filtre de domaine, répétable")
    parser.add_argument("--include-excluded", action="store_true", help="inclut les équipements vendus séparément")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args()

    kb = KnowledgeBase.from_duckdb(args.db)
    print(f"{len(kb.passages)} passages indexés ; rôle={args.role}")
    hits = kb.retrieve(args.query, args.role, args.k, set(args.domain or []) or None, args.include_excluded)
    if not hits:
        print("Aucun passage autorisé ne correspond.")
    for passage, score in hits:
        extract = passage.text.replace("\n", " ")[:160]
        print(f"{score:.3f}  {passage.passage_id}  [{passage.classification}]  {','.join(passage.domains)}  {extract}")


if __name__ == "__main__":
    main()
