import json
from pathlib import Path

import pytest
import yaml

from akl.config import ROOT
from akl.eval_set import canonical_hash, split, validate_structure

DRAFT = ROOT / "eval" / "questions_draft.yml"


def _questions():
    return yaml.safe_load(DRAFT.read_text(encoding="utf-8"))["questions"]


def test_draft_structure_is_valid():
    assert validate_structure(_questions()) == []


def test_split_is_deterministic_disjoint_and_stratified():
    qs = _questions()
    dev, test = split(qs, "42")
    assert split(qs, "42") == (dev, test)
    assert {q["id"] for q in dev}.isdisjoint({q["id"] for q in test})
    assert len(dev) + len(test) == len(qs)
    for t in {q["type"] for q in qs}:
        n_dev = sum(q["type"] == t for q in dev)
        n_test = sum(q["type"] == t for q in test)
        assert abs(n_dev - n_test) <= 1


def test_canonical_hash_ignores_line_endings_and_key_order():
    a = {"b": 1, "a": "x\ny"}
    assert canonical_hash(a) == canonical_hash({"a": "x\ny", "b": 1})
    text = "version: 1\nquestions:\n- id: q1\n"
    assert canonical_hash(yaml.safe_load(text)) == canonical_hash(yaml.safe_load(text.replace("\n", "\r\n")))


def test_structure_errors_are_reported():
    errors = validate_structure([
        {"id": "q1", "type": "kb_public", "question_fr": "x"},
        {"id": "q1", "type": "inconnu", "question_fr": ""},
    ])
    assert any("expected_passage_id" in e for e in errors)
    assert any("double" in e for e in errors)
    assert any("type inconnu" in e for e in errors)


FROZEN = sorted(p for p in (ROOT / "eval").glob("v*/MANIFEST.json"))


@pytest.mark.parametrize("manifest_path", FROZEN, ids=[p.parent.name for p in FROZEN])
def test_frozen_sets_are_unchanged(manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for name, expected in manifest["files"].items():
        data = yaml.safe_load((manifest_path.parent / name).read_text(encoding="utf-8"))
        assert canonical_hash(data) == expected, f"{manifest_path.parent.name}/{name} a été modifié après le gel"
