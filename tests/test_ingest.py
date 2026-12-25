from pathlib import Path

import duckdb
import pytest

from akl.ingest import COLUMNS, decode_line, load, read_rows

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

def test_decode_utf8_line():
    raw = "Volvo Car\u2019s 5/8\u201d line".encode("utf-8")
    stats = {}
    assert decode_line(raw, stats) == "Volvo Car\u2019s 5/8\u201d line"
    assert stats == {"utf8": 1}


def test_decode_cp1252_line():
    stats = {}
    assert decode_line("caf\u00e9 d\u00e9faut".encode("cp1252"), stats) == "caf\u00e9 d\u00e9faut"
    assert stats == {"cp1252": 1}


def test_decode_repairs_c1_controls():
    # « ADMINISTRATION’S » stocké comme cp1252 0x92 réencodé en UTF-8 (C2 92), affiché « Â’ ».
    stats = {}
    assert decode_line(b"ADMINISTRATION\xc2\x92S", stats) == "ADMINISTRATION\u2019S"
    assert stats == {"utf8_c1_repaired": 1}


def test_load_reports_decoding_stats(tmp_path):
    src = tmp_path / "mixed.txt"
    base = "\t".join(["x"] * 29)
    src.write_bytes((base + "\n").encode() + base.replace("x", "caf\u00e9", 1).encode("cp1252") + b"\n")
    stats = {}
    assert load(src, db_path=tmp_path / "t.duckdb", stats=stats) == 2
    assert stats == {"ascii": 1, "cp1252": 1}
