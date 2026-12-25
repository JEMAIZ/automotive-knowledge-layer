"""Chargement et validation du référentiel métier (semantic/glossary.yml).

Le référentiel rattache chaque racine de composant NHTSA à un domaine métier.
Il est la source unique : le seed dbt dbt/seeds/component_domain.csv en est
dérivé par scripts/export_glossary_seed.py, et un test vérifie qu'ils concordent.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from akl.config import ROOT

GLOSSARY_PATH = ROOT / "semantic" / "glossary.yml"
SEED_PATH = ROOT / "dbt" / "seeds" / "component_domain.csv"
SEED_COLUMNS = ["component_root", "domain", "domain_label", "excluded_by_default", "inferable"]


@dataclass(frozen=True)
class Domain:
    key: str
    label: str
    nhtsa_roots: tuple[str, ...]
    synonyms_fr: tuple[str, ...] = field(default_factory=tuple)
    terms_en: tuple[str, ...] = field(default_factory=tuple)
    excluded_by_default: bool = False
    inferable: bool = True


class GlossaryError(ValueError):
    """Référentiel invalide : le message indique le domaine et la valeur en cause."""


def _as_list(value, key: str, name: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise GlossaryError(f"Domaine {key!r} : {name} doit être une liste de chaînes.")
    return value


def load(path: Path = GLOSSARY_PATH) -> dict[str, Domain]:
    """Charge et valide le référentiel. Lève GlossaryError au premier problème."""
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raw_domains = data.get("domains")
    if not isinstance(raw_domains, dict) or not raw_domains:
        raise GlossaryError("Le référentiel doit contenir une section 'domains' non vide.")

    domains: dict[str, Domain] = {}
    owner: dict[str, str] = {}
    for key, spec in raw_domains.items():
        if not isinstance(spec, dict) or not spec.get("label"):
            raise GlossaryError(f"Domaine {key!r} : 'label' manquant.")
        roots = _as_list(spec.get("nhtsa_roots"), key, "nhtsa_roots")
        if not roots:
            raise GlossaryError(f"Domaine {key!r} : aucune racine NHTSA.")
        for root in roots:
            if root != root.strip().upper():
                raise GlossaryError(f"Domaine {key!r} : racine {root!r} non normalisée (majuscules, sans espace en bord).")
            if root in owner:
                raise GlossaryError(f"Racine {root!r} rattachée à deux domaines : {owner[root]!r} et {key!r}.")
            owner[root] = key
        domains[key] = Domain(
            key=key,
            label=spec["label"],
            nhtsa_roots=tuple(roots),
            synonyms_fr=tuple(_as_list(spec.get("synonyms_fr"), key, "synonyms_fr")),
            terms_en=tuple(_as_list(spec.get("terms_en"), key, "terms_en")),
            excluded_by_default=bool(spec.get("excluded_by_default", False)),
            inferable=bool(spec.get("inferable", True)),
        )
    return domains


def seed_rows(domains: dict[str, Domain]) -> list[dict[str, str]]:
    """Une ligne par racine, triées par racine : sortie stable d'un export à l'autre."""
    rows = [
        {
            "component_root": root,
            "domain": d.key,
            "domain_label": d.label,
            "excluded_by_default": str(d.excluded_by_default).lower(),
            "inferable": str(d.inferable).lower(),
        }
        for d in domains.values()
        for root in d.nhtsa_roots
    ]
    return sorted(rows, key=lambda r: r["component_root"])


def seed_csv(domains: dict[str, Domain]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=SEED_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(seed_rows(domains))
    return buf.getvalue()
