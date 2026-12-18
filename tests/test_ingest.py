from pathlib import Path

import duckdb
import pytest

from akl.ingest import COLUMNS, load, read_rows

FIXTURE = Path(__file__).parent / "fixtures" / "FLAT_RCL_sample.txt"


def test_rows_are_padded_to_full_width():
    rows = list(read_rows(FIXTURE))
    assert rows, "le fichier de test ne doit pas être vide"
    assert all(len(r) == len(COLUMNS) for r in rows)


def test_empty_fields_become_null():
    first = next(read_rows(FIXTURE))
    assert first[COLUMNS.index("record_id")] == "1"
    assert first[COLUMNS.index("yeartxt")] == "2020"
    assert first[COLUMNS.index("modeltxt")] == "A1"
    assert first[COLUMNS.index("mfgtxt")] is None


def test_load_writes_every_row(tmp_path):
    expected = len(list(read_rows(FIXTURE)))
    db = tmp_path / "test.duckdb"
    n = load(FIXTURE, db_path=db)
    assert n == expected
    con = duckdb.connect(str(db))
    count = con.execute("SELECT count(*) FROM raw.recalls").fetchone()[0]
    con.close()
    assert count == expected


def test_unexpected_format_fails_explicitly(tmp_path):
    bad = tmp_path / "bad.txt"
    bad.write_text("a\tb\tc\n", encoding="utf-8")
    with pytest.raises(ValueError, match="colonnes"):
        list(read_rows(bad))

def test_failed_load_keeps_previous_table(tmp_path):
    # Un fichier invalide ne doit pas détruire les données déjà chargées.
    db = tmp_path / "test.duckdb"
    load(FIXTURE, db_path=db)
    bad = tmp_path / "bad.txt"
    bad.write_text("a\tb\tc\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load(bad, db_path=db)
    con = duckdb.connect(str(db))
    count = con.execute("SELECT count(*) FROM raw.recalls").fetchone()[0]
    con.close()
    assert count == len(list(read_rows(FIXTURE)))

def test_rows_are_traced(tmp_path):
    # Chaque ligne chargée porte son fichier d'origine et son horodatage de chargement.
    db = tmp_path / "test.duckdb"
    load(FIXTURE, db_path=db)
    con = duckdb.connect(str(db))
    files, missing_ts = con.execute(
        "SELECT count(DISTINCT _source_file), count(*) FILTER (WHERE _loaded_at IS NULL) FROM raw.recalls"
    ).fetchone()
    name = con.execute("SELECT any_value(_source_file) FROM raw.recalls").fetchone()[0]
    con.close()
    assert files == 1 and name == FIXTURE.name
    assert missing_ts == 0