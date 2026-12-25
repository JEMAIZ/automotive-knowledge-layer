"""Contrôles de qualité des données avant le gel du jeu d'évaluation.

    python scripts/data_quality_report.py [--db data/akl.duckdb]

Lecture seule. Les motifs d'encodage sont écrits en échappements Unicode pour ne pas
dépendre de l'encodage de la console ni du fichier source.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import duckdb  # noqa: E402

from akl.config import DB_PATH  # noqa: E402

ABSENT_MAKES = ["RENAULT", "PEUGEOT", "DACIA", "CITROEN", "SKODA", "LADA", "XIAOMI", "BYD"]
MOJIBAKE = ["\u00e2\u20ac", "\u00c2"]  # « â€ » et « Â » : UTF-8 lu comme cp1252
BOILERPLATE = "VEHICLE SAFETY HOTLINE"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--show-residual-notes", type=int, default=0, metavar="N",
                        help="affiche N notes qui contiennent encore la phrase standard")
    args = parser.parse_args()
    con = duckdb.connect(str(args.db), read_only=True)
    try:
        def one(sql, params=None):
            return con.execute(sql, params or []).fetchone()[0]

        placeholders = ",".join("?" * len(ABSENT_MAKES))
        present = con.execute(
            f"select make, count(distinct campaign_id) from marts.bridge_campaign_vehicle "
            f"where make in ({placeholders}) group by 1 order by 1", ABSENT_MAKES
        ).fetchall()
        print("1. Marques censées absentes, trouvées dans le corpus :", present or "aucune")
        print("   BYD Atto :", one("select count(*) from marts.bridge_campaign_vehicle "
                                    "where make = 'BYD' and model_name like '%ATTO%'"))

        cond = " or ".join("strpos(passage_text, ?) > 0" for _ in MOJIBAKE)
        bad = one(f"select count(*) from marts.kb_passages where {cond}", MOJIBAKE)
        bad_campaigns = one(f"select count(distinct campaign_id) from marts.kb_passages where {cond}", MOJIBAKE)
        print(f"2. Passages mal encodés : {bad} (campagnes : {bad_campaigns}) sur",
              one("select count(*) from marts.kb_passages"))

        print("3. Lignes véhicule avec model_year = 9999 :",
              one("select count(*) from marts.bridge_campaign_vehicle where model_year = 9999"),
              "sur", one("select count(*) from marts.bridge_campaign_vehicle"))

        notes = one("select count(*) from marts.kb_passages where passage_type = 'notes'")
        useful = one("select count(*) from marts.kb_passages where passage_type = 'notes' "
                     "and strpos(upper(passage_text), ?) = 0", [BOILERPLATE])
        mixed = one("select count(*) from marts.kb_passages where passage_type = 'notes' "
                    "and strpos(upper(passage_text), ?) > 0 and length(passage_text) > 220", [BOILERPLATE])
        print(f"4. Notes : {notes} ; sans le texte standard : {useful} ; "
              f"texte standard plus autre chose (plus de 220 caractères) : {mixed}")

        if args.show_residual_notes:
            rows = con.execute(
                "select passage_id, passage_text from marts.kb_passages where passage_type = 'notes' "
                "and strpos(upper(passage_text), ?) > 0 order by md5(passage_id) limit ?",
                [BOILERPLATE, args.show_residual_notes],
            ).fetchall()
            print(f"\nNotes contenant encore la phrase standard ({len(rows)} affichées) :")
            for pid, text in rows:
                print(f"--- {pid}\n{text!r}")
    finally:
        con.close()


if __name__ == "__main__":
    main()
