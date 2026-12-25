from pathlib import Path

import pytest

from akl.glossary import SEED_PATH, GlossaryError, load, seed_csv


def test_glossary_loads_and_covers_known_roots():
    domains = load()
    roots = {r for d in domains.values() for r in d.nhtsa_roots}
    assert len(domains) == 14
    assert len(roots) == 41  # racines relevées sur le fichier réel le 25/12/2026
    assert "FUEL SYSTEM, GASOLINE" in roots  # piège YAML : la virgule ne doit pas couper la racine


def test_domain_flags():
    domains = load()
    # Plus aucune exclusion par défaut : EQUIPMENT couvre aussi des pièces montées sur des véhicules.
    assert not any(d.excluded_by_default for d in domains.values())
    assert domains["autre"].inferable is False
    assert all(d.inferable for k, d in domains.items() if k != "autre")


def test_seed_is_in_sync_with_glossary():
    # Si ce test échoue : python scripts/export_glossary_seed.py
    assert SEED_PATH.read_text(encoding="utf-8") == seed_csv(load())


def _write(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "g.yml"
    p.write_text(body, encoding="utf-8")
    return p


def test_root_in_two_domains_is_rejected(tmp_path):
    body = """
domains:
  a: {label: A, nhtsa_roots: [ENGINE]}
  b: {label: B, nhtsa_roots: [ENGINE]}
"""
    with pytest.raises(GlossaryError, match="deux domaines"):
        load(_write(tmp_path, body))


def test_unnormalised_root_is_rejected(tmp_path):
    body = """
domains:
  a: {label: A, nhtsa_roots: [engine]}
"""
    with pytest.raises(GlossaryError, match="non normalisée"):
        load(_write(tmp_path, body))


def test_domain_without_roots_is_rejected(tmp_path):
    body = """
domains:
  a: {label: A, nhtsa_roots: []}
"""
    with pytest.raises(GlossaryError, match="aucune racine"):
        load(_write(tmp_path, body))
