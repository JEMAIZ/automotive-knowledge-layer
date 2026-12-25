"""Point d'entrée CLI de l'ingestion (EL). Appelé par le DAG Airflow et par la CI.

    python scripts/run_ingest.py data/FLAT_RCL_POST_2010.txt
    python scripts/run_ingest.py tests/fixtures/FLAT_RCL_sample.txt --db data/ci.duckdb
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from akl.config import DB_PATH  # noqa: E402
from akl.ingest import load  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Charge le fichier plat NHTSA dans raw.recalls")
    parser.add_argument("source", type=Path)
    parser.add_argument("--db", type=Path, default=DB_PATH)
    args = parser.parse_args()
    stats: dict = {}
    n = load(args.source, db_path=args.db, stats=stats)
    print(f"{n} lignes chargées dans raw.recalls ({args.db})")
    print("Décodage :", ", ".join(f"{k}={v}" for k, v in sorted(stats.items())))


if __name__ == "__main__":
    main()
