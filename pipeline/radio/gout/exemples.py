"""Exemples d'entraînement et jeu d'examen.

- Positifs : titres de la bibliothèque (poids d'écoute) et « oui » de leçon.
- Négatifs : « non » de leçon, et le fond, c'est-à-dire les dépôts sans vote, sous-pondérés
  (`poids_fond`) : ce que la radio reçoit sans qu'on l'ait jugé, contre quoi la bibliothèque se
  détache. Ils remplacent les négatifs faibles tirés de Deezer jusqu'au 2026-11-28, qui ne pesaient
  que 0,018 d'AUC (docs/recherches/2026-11-27-gout-references.md).
- « Passer » est ignoré. Un vote l'emporte sur la provenance du titre.
- Un titre voté à l'examen n'est jamais un exemple d'entraînement, ni une autre version de lui
  (même clé de dédoublonnage) dans la bibliothèque.
"""

import sqlite3
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from radio.bibliotheque.poids import WEIGHT_CAP, poids_ecoute
from radio.empreintes.table import TableEmpreintes

Floats = npt.NDArray[np.float64]
Ints = npt.NDArray[np.int64]

CATEGORIES = ("library", "vote_yes", "vote_no", "fond")
LIBRARY, VOTE_YES, VOTE_NO, FOND = range(len(CATEGORIES))
# Un vote est un jugement direct : il pèse autant que le titre le plus écouté de la bibliothèque.
VOTE_WEIGHT = WEIGHT_CAP


class ExemplesManquantsError(Exception):
    """Il faut des exemples positifs et négatifs de poids non nul."""


@dataclass(frozen=True)
class Dataset:
    rows: Ints  # indices dans la TableEmpreintes
    labels: Ints  # 1 positif, 0 négatif
    base_weights: Floats  # avant le fond et l'équilibrage
    categories: Ints  # index dans CATEGORIES

    def counts(self) -> dict[str, int]:
        return {name: int((self.categories == i).sum()) for i, name in enumerate(CATEGORIES)}


@dataclass(frozen=True)
class Examen:
    rows: Ints
    labels: Ints


@dataclass(frozen=True)
class Labels:
    train: Dataset
    exam: Examen
    n_votes_unmeasured: int
    n_votes: int


def build_labels(
    conn: sqlite3.Connection,
    table: TableEmpreintes,
    fenetre_examen: int,
    exclure: frozenset[int] = frozenset(),
) -> Labels:
    """`exclure` : des dépôts laissés hors du fond, pour noter ceux-là avec un modèle qui ne les a
    pas appris (radio/gout/modele.py, `renoter`)."""
    index = {int(t): i for i, t in enumerate(table.track_ids)}
    votes = conn.execute(
        """
        SELECT titre_id AS tid, type, vote, voted_at FROM votes
        WHERE vote != 'passer' ORDER BY voted_at, titre_id
        """
    ).fetchall()
    unmeasured = sum(1 for v in votes if v["tid"] not in index)
    exam_ids = {v["tid"] for v in votes if v["type"] == "examen"}
    exam = [v for v in votes if v["type"] == "examen" and v["tid"] in index][-fenetre_examen:]
    lesson = {v["tid"]: v["vote"] for v in votes if v["type"] == "lecon" and v["tid"] in index}
    keys = {int(r[0]): str(r[1]) for r in conn.execute("SELECT titre_id, dedupe_key FROM titres")}
    plays = {
        int(r[0]): int(r[1])
        for r in conn.execute(
            "SELECT titre_id, plays FROM titres WHERE provenance = 'bibliotheque'"
        )
    }
    exam_keys = {keys[t] for t in exam_ids if t in keys}

    rows: list[int] = []
    labels: list[int] = []
    base: list[float] = []
    cats: list[int] = []
    for i, (tid, provenance) in enumerate(
        zip(table.track_ids.tolist(), table.provenances, strict=True)
    ):
        if tid in exam_ids:
            continue
        if tid in lesson:
            yes = lesson[tid] == "oui"
            label, weight, cat = int(yes), VOTE_WEIGHT, VOTE_YES if yes else VOTE_NO
        elif provenance == "bibliotheque":
            if keys[tid] in exam_keys:
                continue  # autre version d'un titre d'examen : elle le révélerait au modèle
            label, weight, cat = 1, poids_ecoute(plays.get(tid, 0)), LIBRARY
        elif tid in exclure:
            continue
        else:
            label, weight, cat = 0, 1.0, FOND
        rows.append(i)
        labels.append(label)
        base.append(weight)
        cats.append(cat)
    train = Dataset(
        rows=np.array(rows, dtype=np.int64),
        labels=np.array(labels, dtype=np.int64),
        base_weights=np.array(base, dtype=np.float64),
        categories=np.array(cats, dtype=np.int64),
    )
    exam_set = Examen(
        rows=np.array([index[v["tid"]] for v in exam], dtype=np.int64),
        labels=np.array([int(v["vote"] == "oui") for v in exam], dtype=np.int64),
    )
    return Labels(train, exam_set, unmeasured, len(votes))


def weights(ds: Dataset, poids_fond: float) -> Floats:
    """Fond sous-pondéré, puis chaque classe ramenée à un poids total de 1 : le C de la régression
    ne dépend pas de la taille de la bibliothèque."""
    w = ds.base_weights.copy()
    w[ds.categories == FOND] *= poids_fond
    pos, neg = w[ds.labels == 1].sum(), w[ds.labels == 0].sum()
    if pos == 0 or neg == 0:
        raise ExemplesManquantsError("il faut des exemples positifs et négatifs")
    w[ds.labels == 1] /= pos
    w[ds.labels == 0] /= neg
    return w
