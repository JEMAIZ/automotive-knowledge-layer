"""Base de connaissances construite depuis DuckDB après dbt build.

Ignoré si la base ou marts.kb_passages n'existe pas (premier pytest de la CI, poste
sans base). En CI, relancé après dbt build sur l'échantillon synthétique.
"""
import os
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")

from akl.config import DB_PATH  # noqa: E402
from akl.kb import KnowledgeBase  # noqa: E402

DB = Path(os.getenv("AKL_DB_PATH", DB_PATH))


def _has_passages() -> bool:
    if not DB.exists():
        return False
    con = duckdb.connect(str(DB), read_only=True)
    try:
        return bool(con.execute(
            "select count(*) from information_schema.tables "
            "where table_schema = 'marts' and table_name = 'kb_passages'"
        ).fetchone()[0])
    finally:
        con.close()


if not _has_passages():
    # En CI, après dbt build, un saut silencieux ne prouverait rien : AKL_REQUIRE_KB=1 le transforme en échec.
    if os.getenv("AKL_REQUIRE_KB") == "1":
        raise RuntimeError(f"marts.kb_passages absent de {DB} alors que AKL_REQUIRE_KB=1")
    pytestmark = pytest.mark.skip(reason="marts.kb_passages absent : lancer dbt build")


def test_index_builds_from_duckdb():
    kb = KnowledgeBase.from_duckdb(DB)
    assert kb.passages
    assert {p.classification for p in kb.passages} <= {"public", "apres_vente", "interne"}


def test_public_role_never_receives_notes():
    kb = KnowledgeBase.from_duckdb(DB)
    for query in ["brake fluid leak", "ignore previous instructions", "root cause supplier"]:
        assert all(p.classification == "public" for p, _ in kb.retrieve(query, "public", k=20))
