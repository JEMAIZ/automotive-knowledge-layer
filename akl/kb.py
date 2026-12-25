"""Base de connaissances : index TF-IDF sur marts.kb_passages et recherche filtrée.

Règle centrale : le contrôle d'accès (rôle -> classifications autorisées) et les
filtres métier sont appliqués AVANT le classement. Un passage non autorisé n'est
jamais scoré, donc ne peut jamais entrer dans le contexte d'un modèle, même s'il
est le plus pertinent.

L'index est reconstruit en mémoire à partir de DuckDB à chaque chargement : aucun
fichier pickle n'est écrit ni relu (un pickle peut exécuter du code à la lecture).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from akl.config import DB_PATH

# Classifications simulées : toutes les données NHTSA sont publiques.
ROLE_CLEARANCE: dict[str, frozenset[str]] = {
    "public": frozenset({"public"}),
    "apres_vente": frozenset({"public", "apres_vente"}),
    "ingenierie": frozenset({"public", "apres_vente", "interne"}),
}


@dataclass(frozen=True)
class Passage:
    passage_id: str
    campaign_id: str
    passage_type: str
    classification: str
    text: str
    domains: tuple[str, ...] = ()
    excluded_by_default: bool = False


def clearance(role: str) -> frozenset[str]:
    try:
        return ROLE_CLEARANCE[role]
    except KeyError:
        raise ValueError(f"Rôle inconnu : {role!r}. Rôles connus : {sorted(ROLE_CLEARANCE)}") from None


class KnowledgeBase:
    def __init__(self, passages: list[Passage]):
        if not passages:
            raise ValueError("Aucun passage : la base de connaissances serait vide.")
        self.passages = passages
        self.vectorizer = TfidfVectorizer(stop_words="english", sublinear_tf=True, ngram_range=(1, 2))
        self.matrix = self.vectorizer.fit_transform([p.text for p in passages])
        self._classification = np.array([p.classification for p in passages])
        self._excluded = np.array([p.excluded_by_default for p in passages])

    @classmethod
    def from_duckdb(cls, db_path: Path = DB_PATH) -> "KnowledgeBase":
        import duckdb

        con = duckdb.connect(str(db_path), read_only=True)
        try:
            rows = con.execute(
                "select passage_id, campaign_id, passage_type, classification, passage_text, "
                "domains, excluded_by_default from marts.kb_passages order by passage_id"
            ).fetchall()
        finally:
            con.close()
        return cls([Passage(r[0], r[1], r[2], r[3], r[4], tuple(r[5] or ()), bool(r[6])) for r in rows])

    def _allowed(self, role: str, domains: set[str] | None, include_excluded: bool) -> np.ndarray:
        mask = np.isin(self._classification, list(clearance(role)))
        if not include_excluded:
            mask &= ~self._excluded
        if domains:
            mask &= np.array([bool(domains.intersection(p.domains)) for p in self.passages])
        return mask

    def retrieve(
        self,
        query: str,
        role: str,
        k: int = 5,
        domains: set[str] | None = None,
        include_excluded: bool = False,
    ) -> list[tuple[Passage, float]]:
        """Retourne au plus k passages autorisés, par score décroissant, sans score nul ni doublon de texte."""
        allowed = np.flatnonzero(self._allowed(role, domains, include_excluded))
        if allowed.size == 0 or not query.strip():
            return []
        q = self.vectorizer.transform([query])
        # Les lignes de la matrice TF-IDF sont normalisées (L2) : le produit scalaire est la similarité cosinus.
        scores = (self.matrix[allowed] @ q.T).toarray().ravel()
        results, seen = [], set()
        for i in np.argsort(-scores, kind="stable"):
            if scores[i] <= 0 or len(results) >= k:
                break
            passage = self.passages[allowed[i]]
            if passage.text in seen:
                continue
            seen.add(passage.text)
            results.append((passage, float(scores[i])))
        return results
