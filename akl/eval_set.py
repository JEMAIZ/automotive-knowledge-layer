"""Gel du jeu d'évaluation : validation contre la base, répartition développement / test, empreintes.

Règles :
- la répartition est déterministe : tri par md5(id || ':' || graine) au sein de chaque type,
  première moitié (arrondie à l'inférieur) en développement, le reste en test ;
- l'empreinte d'un jeu est le SHA-256 de son contenu sérialisé en JSON canonique, pas des octets du
  fichier : la conversion des fins de ligne par git sous Windows ne la change pas ;
- le jeu de développement sert à calibrer (seuil de refus, réglages) ; le jeu de test ne sert
  qu'à la mesure finale.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict

TYPES = ("kb_public", "kb_apres_vente", "kb_interne", "sans_reponse")


def canonical_hash(obj) -> str:
    payload = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def split(questions: list[dict], seed: str = "42") -> tuple[list[dict], list[dict]]:
    by_type = defaultdict(list)
    for q in questions:
        by_type[q["type"]].append(q)
    dev, test = [], []
    for t in TYPES:
        items = sorted(by_type.get(t, []), key=lambda q: hashlib.md5(f"{q['id']}:{seed}".encode()).hexdigest())
        half = len(items) // 2
        dev += items[:half]
        test += items[half:]
    key = lambda q: q["id"]  # noqa: E731
    return sorted(dev, key=key), sorted(test, key=key)


def validate_structure(questions: list[dict]) -> list[str]:
    errors, seen = [], set()
    for q in questions:
        qid = q.get("id", "?")
        if qid in seen:
            errors.append(f"{qid} : identifiant en double")
        seen.add(qid)
        if q.get("type") not in TYPES:
            errors.append(f"{qid} : type inconnu {q.get('type')!r}")
        if not q.get("question_fr"):
            errors.append(f"{qid} : question_fr manquante")
        if q.get("type") == "sans_reponse":
            if q.get("expected_campaigns"):
                errors.append(f"{qid} : une question sans réponse ne doit pas avoir de campagne attendue")
        elif not q.get("expected_passage_id"):
            errors.append(f"{qid} : expected_passage_id manquant")
    return errors


def validate_against_db(questions: list[dict], con) -> list[str]:
    """Vérifie les questions contre marts.kb_passages et marts.bridge_campaign_vehicle."""
    errors = []
    for q in questions:
        qid = q["id"]
        if q["type"] != "sans_reponse":
            row = con.execute(
                "select classification from marts.kb_passages where passage_id = ?", [q["expected_passage_id"]]
            ).fetchone()
            if row is None:
                errors.append(f"{qid} : passage {q['expected_passage_id']} absent de marts.kb_passages")
            continue
        check = q.get("absence_check") or {}
        if "make" in check:
            sql = "select count(*) from marts.bridge_campaign_vehicle where make = ?"
            params = [check["make"]]
            if "model_like" in check:
                sql += " and model_name like ?"
                params.append(f"%{check['model_like']}%")
            n = con.execute(sql, params).fetchone()[0]
            if n:
                errors.append(f"{qid} : {params} présent dans le corpus ({n} lignes), la question a une réponse")
    return errors
