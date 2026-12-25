"""Le tirage doit être reproductible et ne retenir que des campagnes à un seul domaine."""
import os
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")

from akl.config import DB_PATH  # noqa: E402
from akl.eval_sampling import sample  # noqa: E402

DB = Path(os.getenv("AKL_DB_PATH", DB_PATH))


def _ready() -> bool:
    if not DB.exists():
        return False
    con = duckdb.connect(str(DB), read_only=True)
    try:
        return bool(con.execute(
            "select count(*) from information_schema.tables where table_schema='marts' and table_name='kb_passages'"
        ).fetchone()[0])
    finally:
        con.close()


pytestmark = pytest.mark.skipif(not _ready(), reason="marts.kb_passages absent : lancer dbt build")


@pytest.fixture
def con():
    c = duckdb.connect(str(DB), read_only=True)
    yield c
    c.close()


def test_same_seed_same_sample(con):
    assert sample(con, 2, "42") == sample(con, 2, "42")


def test_one_domain_per_campaign_and_no_duplicate(con):
    rows = sample(con, 3, "42")
    ids = [r["campaign_id"] for r in rows]
    assert len(ids) == len(set(ids))
    multi = con.execute(
        """select b.campaign_id from marts.bridge_campaign_component b
           join marts.dim_component_domain d using (component_root)
           group by 1 having count(distinct d.domain) > 1"""
    ).fetchall()
    assert not set(ids) & {m[0] for m in multi}


def test_per_domain_limit_and_public_text_present(con):
    rows = sample(con, 1, "42")
    domains = [r["domain"] for r in rows]
    assert len(domains) == len(set(domains))
    assert all(r["defaut_consequence"] for r in rows)
