import pytest

from akl.kb import KnowledgeBase, Passage


def _p(pid, cls, text, domains=("freinage",), excluded=False):
    campaign, ptype = pid.split(":")
    return Passage(pid, campaign, ptype, cls, text, tuple(domains), excluded)


@pytest.fixture
def kb():
    return KnowledgeBase([
        _p("C1:defaut_consequence", "public", "Brake master cylinder seal may leak brake fluid."),
        _p("C1:notes", "interne", "Brake fluid leak root cause: supplier seal lot 42, brake fluid leak confirmed."),
        _p("C1:reparation", "apres_vente", "Dealers will replace the brake master cylinder."),
        _p("C2:defaut_consequence", "public", "Air bag inflator may rupture.", domains=("retenue",)),
        _p("C3:defaut_consequence", "public", "Tow strap brake hook may break.", domains=("equipement",), excluded=True),
        _p("C4:defaut_consequence", "public", "Brake master cylinder seal may leak brake fluid."),  # texte identique à C1
    ])


def test_public_role_never_sees_internal_even_if_best_match(kb):
    # La note interne est le meilleur résultat pour cette requête, mais le rôle public ne doit jamais la voir.
    best_overall = kb.retrieve("brake fluid leak root cause supplier seal", "ingenierie", k=1)
    assert best_overall[0][0].classification == "interne"
    public = kb.retrieve("brake fluid leak root cause supplier seal", "public", k=10)
    assert public and all(p.classification == "public" for p, _ in public)


def test_filter_is_applied_before_ranking(kb):
    # Avec k=1, un filtre appliqué après le classement renverrait la note interne puis rien.
    hits = kb.retrieve("brake fluid leak root cause supplier seal", "public", k=1)
    assert len(hits) == 1 and hits[0][0].classification == "public"


def test_after_sales_role_clearance(kb):
    classes = {p.classification for p, _ in kb.retrieve("brake master cylinder", "apres_vente", k=10)}
    assert classes == {"public", "apres_vente"}


def test_domain_filter(kb):
    hits = kb.retrieve("may rupture break leak", "public", k=10, domains={"retenue"})
    assert [p.passage_id for p, _ in hits] == ["C2:defaut_consequence"]


def test_equipment_excluded_by_default(kb):
    assert all(p.campaign_id != "C3" for p, _ in kb.retrieve("tow strap hook", "public", k=10))
    hits = kb.retrieve("tow strap hook", "public", k=10, include_excluded=True)
    assert hits[0][0].campaign_id == "C3"


def test_identical_texts_are_deduplicated(kb):
    texts = [p.text for p, _ in kb.retrieve("brake master cylinder seal leak", "public", k=10)]
    assert len(texts) == len(set(texts))


def test_no_match_returns_nothing(kb):
    assert kb.retrieve("windshield wiper motor", "public") == []
    assert kb.retrieve("   ", "public") == []


def test_unknown_role_is_rejected(kb):
    with pytest.raises(ValueError, match="Rôle inconnu"):
        kb.retrieve("brake", "admin")


def test_empty_base_is_rejected():
    with pytest.raises(ValueError, match="vide"):
        KnowledgeBase([])
