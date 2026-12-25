"""Régénère dbt/seeds/component_domain.csv à partir de semantic/glossary.yml.

    python scripts/export_glossary_seed.py           # écrit le seed
    python scripts/export_glossary_seed.py --check   # échoue si le seed n'est pas à jour
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from akl.glossary import SEED_PATH, load, seed_csv  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    expected = seed_csv(load())
    current = SEED_PATH.read_text(encoding="utf-8") if SEED_PATH.exists() else ""
    if args.check:
        if current != expected:
            print(f"{SEED_PATH} n'est pas à jour : lancez python scripts/export_glossary_seed.py")
            return 1
        print("Seed à jour.")
        return 0
    SEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    SEED_PATH.write_text(expected, encoding="utf-8", newline="\n")
    print(f"{expected.count(chr(10)) - 1} racines écrites dans {SEED_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
