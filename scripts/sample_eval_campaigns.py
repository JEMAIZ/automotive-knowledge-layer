"""Exporte un tirage reproductible de campagnes réelles, pour rédiger les questions d'évaluation.

    python scripts/sample_eval_campaigns.py                       # 4 campagnes par domaine, graine 42
    python scripts/sample_eval_campaigns.py --per-domain 5 --seed 7

Sortie : data/eval_candidates_seed<graine>.csv (data/ est ignoré par git).
Le fichier sert de matière première ; seuls les identifiants de campagne entrent dans les jeux d'évaluation.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import duckdb  # noqa: E402

from akl.config import DATA_DIR, DB_PATH  # noqa: E402
from akl.eval_sampling import COLUMNS, sample  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Tirage reproductible de campagnes pour l'évaluation")
    parser.add_argument("--per-domain", type=int, default=4)
    parser.add_argument("--seed", default="42")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    con = duckdb.connect(str(args.db), read_only=True)
    try:
        rows = sample(con, args.per_domain, args.seed)
    finally:
        con.close()

    out = args.out or DATA_DIR / f"eval_candidates_seed{args.seed}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    ids = ",".join(r["campaign_id"] for r in rows)
    print(f"{len(rows)} campagnes écrites dans {out}")
    print("Par domaine :", dict(sorted(Counter(r["domain"] for r in rows).items())))
    print("Empreinte du tirage (SHA-256 des identifiants) :", hashlib.sha256(ids.encode()).hexdigest())


if __name__ == "__main__":
    main()
