"""Simule une deuxième livraison NHTSA sur la base de démo, pour montrer
l'incrémental et le snapshot SCD2.

  - révision récente : TEST24V008 passe de 900 à 1500 véhicules (dans la fenêtre lookback)
  - nouvelle campagne : TEST24V009 reçue le 2024-08-05
  - avec --late : révision ancienne de TEST22V002 (5000 -> 6200), HORS fenêtre :
    l'incrémental ne la voit pas, le test singulier échoue, le snapshot la trace.

    python scripts/simulate_batch2.py --db data/akl.duckdb [--late]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import duckdb


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=Path("data/akl.duckdb"))
    parser.add_argument("--late", action="store_true", help="ajoute une révision hors fenêtre")
    args = parser.parse_args()

    con = duckdb.connect(str(args.db))
    con.execute("UPDATE raw.recalls SET potaff = '1500' WHERE campno = 'TEST24V008'")
    con.execute("DELETE FROM raw.recalls WHERE campno = 'TEST24V009'")
    con.execute(
        """
        INSERT INTO raw.recalls (record_id, campno, maketxt, modeltxt, yeartxt, compname,
                                 mfgname, rcltypecd, potaff, rcdate, desc_defect,
                                 consequence_defect, corrective_action, do_not_drive, park_outside)
        VALUES ('13', 'TEST24V009', 'NOVA', 'N3', '2024', 'ELECTRICAL SYSTEM:BATTERY',
                'NOVA CARS', 'V', '400', '20240805',
                'The battery cable may chafe.', 'A short circuit can cause a fire.',
                'Dealers will reroute the cable.', 'No', 'Yes')
        """
    )
    if args.late:
        con.execute("UPDATE raw.recalls SET potaff = '6200' WHERE campno = 'TEST22V002'")
    con.close()
    print("Livraison 2 simulée" + (" (avec révision tardive)" if args.late else ""))


if __name__ == "__main__":
    main()
