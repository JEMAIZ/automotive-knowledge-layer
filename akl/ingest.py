"""Ingestion du fichier plat NHTSA des rappels dans DuckDB (table raw.recalls).

Le fichier est tabulé, sans en-tête. L'ordre des colonnes doit être vérifié
contre RCL.txt avant toute ingestion. Le chargement échoue explicitement si le
nombre de colonnes d'une ligne sort de la plage attendue.
"""
from __future__ import annotations

import csv
from pathlib import Path

import duckdb

from akl.config import DB_PATH

COLUMNS = [
    "record_id", "campno", "maketxt", "modeltxt", "yeartxt", "mfgcampno",
    "compname", "mfgname", "bgman", "endman", "rcltypecd", "potaff", "odate",
    "influenced_by", "mfgtxt", "rcdate", "datea", "rpno", "fmvss",
    "desc_defect", "consequence_defect", "corrective_action", "notes",
    "rcl_cmpt_id", "mfr_comp_name", "mfr_comp_desc", "mfr_comp_ptno",
    "do_not_drive", "park_outside",
]
MIN_COLUMNS = 23  # jusqu'à "notes" ; les colonnes suivantes ont été ajoutées plus tard
BATCH_SIZE = 10_000


def decode_line(raw: bytes, stats: dict | None = None) -> str:
    """Décode une ligne du fichier NHTSA, qui mélange UTF-8 et cp1252.

    1. UTF-8 strict d'abord : c'est le cas des textes récents (« ’ », « ” »).
    2. Les caractères de contrôle C1 (U+0080 à U+009F) obtenus ainsi viennent d'un
       cp1252 réencodé en UTF-8 (« Â’ » à l'affichage) : on les relit en cp1252.
    3. Si l'UTF-8 échoue, la ligne est en cp1252 (textes anciens).
    Une ligne cp1252 qui serait aussi de l'UTF-8 valide (« Ã© ») serait mal lue :
    cas jugé improbable, à surveiller avec scripts/data_quality_report.py.
    """
    def count(key):
        if stats is not None:
            stats[key] = stats.get(key, 0) + 1

    if raw.isascii():
        count("ascii")
        return raw.decode("ascii")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        count("cp1252")
        return raw.decode("cp1252", errors="replace")
    if any("\x80" <= ch <= "\x9f" for ch in text):
        count("utf8_c1_repaired")
        return "".join(
            bytes([ord(ch)]).decode("cp1252", errors="replace") if "\x80" <= ch <= "\x9f" else ch
            for ch in text
        )
    count("utf8")
    return text


def read_rows(path: Path, stats: dict | None = None):
    """Lit le fichier ligne à ligne et complète chaque ligne à la largeur de COLUMNS.

    Si stats est fourni, il reçoit le nombre de lignes par mode de décodage.
    """
    def lines():
        with open(path, "rb") as f:
            for raw in f:
                yield decode_line(raw.rstrip(b"\r\n"), stats)

    reader = csv.reader(lines(), delimiter="\t", quoting=csv.QUOTE_NONE)
    for lineno, row in enumerate(reader, 1):
        if not row or all(not c.strip() for c in row):
            continue
        if len(row) < MIN_COLUMNS or len(row) > len(COLUMNS):
            raise ValueError(
                f"Ligne {lineno} : {len(row)} colonnes, attendu {MIN_COLUMNS} à {len(COLUMNS)}. "
                "Le format NHTSA a peut-être changé : vérifiez RCL.txt."
            )
        values = [c.strip() or None for c in row]
        yield values + [None] * (len(COLUMNS) - len(values))


def load(path: Path, db_path: Path = DB_PATH, stats: dict | None = None) -> int:
    """Charge le fichier dans raw.recalls. Toutes les colonnes sont en VARCHAR : aucun typage ici.

    Le chargement est transactionnel : si le fichier est invalide, l'ancienne
    table est conservée intacte au lieu d'être vidée.
    Deux colonnes techniques tracent chaque ligne : _loaded_at (quand) et _source_file (d'où).
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path))
    cols_sql = ", ".join(f'"{c}" VARCHAR' for c in COLUMNS)
    col_list = ", ".join(f'"{c}"' for c in COLUMNS)
    placeholders = ",".join("?" * (len(COLUMNS) + 1))
    insert = f'INSERT INTO raw.recalls ({col_list}, "_source_file") VALUES ({placeholders})'

    con.begin()
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw")
        con.execute(
            f"CREATE OR REPLACE TABLE raw.recalls ({cols_sql}, "
            '"_loaded_at" TIMESTAMP DEFAULT current_timestamp, "_source_file" VARCHAR)'
        )
        n, batch = 0, []
        for row in read_rows(path, stats):
            batch.append(row + [path.name])
            n += 1
            if len(batch) >= BATCH_SIZE:
                con.executemany(insert, batch)
                batch.clear()
        if batch:
            con.executemany(insert, batch)
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    return n