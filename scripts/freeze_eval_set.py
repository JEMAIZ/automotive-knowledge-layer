"""Gèle le jeu d'évaluation : eval/questions_draft.yml -> eval/v1/{dev,test}.yml + MANIFEST.json.

    python scripts/freeze_eval_set.py            # valide contre data/akl.duckdb puis écrit eval/v1/
    python scripts/freeze_eval_set.py --check    # vérifie que les fichiers gelés n'ont pas changé

Refuse d'écraser un jeu déjà gelé : une correction crée une nouvelle version (eval/v2/).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml  # noqa: E402

from akl.config import DB_PATH, ROOT  # noqa: E402
from akl.eval_set import canonical_hash, split, validate_against_db, validate_structure  # noqa: E402

DRAFT = ROOT / "eval" / "questions_draft.yml"


def check(version_dir: Path) -> int:
    manifest = json.loads((version_dir / "MANIFEST.json").read_text(encoding="utf-8"))
    bad = 0
    for name, expected in manifest["files"].items():
        data = yaml.safe_load((version_dir / name).read_text(encoding="utf-8"))
        actual = canonical_hash(data)
        status = "ok" if actual == expected else "MODIFIÉ"
        bad += actual != expected
        print(f"{name} : {status}")
    return 1 if bad else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", default="v1")
    parser.add_argument("--seed", default="42")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    out = ROOT / "eval" / args.version
    if args.check:
        return check(out)
    if (out / "MANIFEST.json").exists():
        print(f"{out} est déjà gelé : créez une nouvelle version (--version v2).")
        return 1

    draft = yaml.safe_load(DRAFT.read_text(encoding="utf-8"))
    questions = draft["questions"]
    errors = validate_structure(questions)
    import duckdb

    con = duckdb.connect(str(args.db), read_only=True)
    try:
        errors += validate_against_db(questions, con)
        passages = con.execute("select count(*) from marts.kb_passages").fetchone()[0]
    finally:
        con.close()
    if errors:
        print("Gel refusé :")
        for e in errors:
            print(" -", e)
        return 1

    dev, test = split(questions, args.seed)
    out.mkdir(parents=True, exist_ok=True)
    common = {"version": args.version, "frozen_on": date.today().isoformat(), "split_seed": args.seed,
              "source_sample": draft["source_sample"], "rules": draft["rules"]}
    files = {}
    for name, part, usage in [("dev.yml", dev, "calibration et réglages"), ("test.yml", test, "mesure finale uniquement")]:
        doc = {**common, "split": name.removesuffix(".yml"), "usage": usage, "questions": part}
        (out / name).write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=120),
                                encoding="utf-8", newline="\n")
        files[name] = canonical_hash(doc)

    counts = {n: {t: sum(q["type"] == t for q in part) for t in sorted({q["type"] for q in questions})}
              for n, part in (("dev", dev), ("test", test))}
    manifest = {"version": args.version, "frozen_on": common["frozen_on"], "split_seed": args.seed,
                "hash_method": "SHA-256 du JSON canonique (clés triées, UTF-8), insensible aux fins de ligne",
                "draft_hash": canonical_hash(draft), "kb_passages_at_freeze": passages,
                "counts": counts, "files": files}
    (out / "MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8", newline="\n")
    print(f"Jeu gelé dans {out}")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
