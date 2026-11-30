"""Modèle de goût : régression logistique sur l'empreinte audio (décision du 2026-09-30,
docs/recherches/2026-09-30-modele-audio-seul.md).

Les dépôts en attente sont classés famille par famille (découvertes, nouveautés) ; les mieux
notés de chaque famille sont retenus, en nombre fixé par la grille d'antenne
(docs/recherches/2026-10-02-cycle-de-vie.md), et jamais sous le plancher de score de leur famille
(décision du 2026-10-19 pour les nouveautés : `plancher_nouveautes`).
Seuls les votes d'examen jugent : un nouveau modèle n'est mis en service que si son AUC d'examen
n'est pas inférieure à celle du modèle en service.
"""

import hashlib
import json
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import numpy.typing as npt
import sklearn
from scipy.stats import binomtest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import StandardScaler

from radio.empreintes.effnet import MODEL_TAG
from radio.empreintes.table import TableEmpreintes, charger_empreintes
from radio.gout.exemples import Dataset, ExemplesManquantsError, build_labels, weights
from radio.socle.config import GoutConfig

Floats = npt.NDArray[np.float64]
Ints = npt.NDArray[np.int64]


@dataclass(frozen=True)
class TauxOui:
    n: int
    yes: int
    low: float
    high: float

    @property
    def rate(self) -> float:
        return self.yes / self.n


def taux_oui(labels: Ints) -> TauxOui | None:
    """Taux de oui, intervalle de Wilson à 95 %."""
    n, yes = len(labels), int(labels.sum())
    if n == 0:
        return None
    ci = binomtest(yes, n).proportion_ci(confidence_level=0.95, method="wilson")
    return TauxOui(n, yes, float(ci.low), float(ci.high))


def auc(labels: Ints, scores: Floats) -> float | None:
    if len(np.unique(labels)) < 2:
        return None
    return float(roc_auc_score(labels, scores))


def fit(table: TableEmpreintes, ds: Dataset, cfg: GoutConfig) -> Pipeline:
    model = make_pipeline(StandardScaler(), LogisticRegression(C=cfg.c, max_iter=3000))
    return model.fit(
        table.audio[ds.rows],
        ds.labels,
        logisticregression__sample_weight=weights(ds, cfg.poids_fond),
    )


def predict(model: Pipeline, table: TableEmpreintes, rows: Ints) -> Floats:
    if len(rows) == 0:
        return np.zeros(0)
    return np.asarray(model.predict_proba(table.audio[rows])[:, 1], dtype=np.float64)


def _serving_row(conn: sqlite3.Connection) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT modele_id, file FROM modeles WHERE promoted = 1 ORDER BY modele_id DESC LIMIT 1"
    ).fetchone()
    return row


def id_en_service(conn: sqlite3.Connection) -> int | None:
    row = _serving_row(conn)
    return None if row is None else int(row["modele_id"])


def en_service(conn: sqlite3.Connection, models_dir: Path) -> tuple[int, Pipeline] | None:
    row = _serving_row(conn)
    if row is None:
        return None
    return int(row["modele_id"]), joblib.load(models_dir / row["file"])


@dataclass(frozen=True)
class Attente:
    """Les dépôts notés qui attendent l'antenne : combien, combien retenus, combien écartés par le
    plancher alors qu'une place restait."""

    n: int
    retenu: int
    sous_plancher: int


def _pending(conn: sqlite3.Connection) -> dict[int, tuple[str, int]]:
    """Les dépôts en attente (fichier encore là : ni publiés ni effacés), avec leur famille et
    leur artiste."""
    return {
        int(t): (str(famille), int(artist))
        for t, famille, artist in conn.execute(
            "SELECT titre_id, famille, artiste_id FROM titres "
            "WHERE provenance = 'depot' AND file IS NOT NULL"
        )
    }


def ecrire_notes(
    conn: sqlite3.Connection,
    modele_id: int,
    notes: Mapping[int, float],
    keep: Mapping[str, int],
    floor: Mapping[str, float],
) -> None:
    """Écrit les notes des dépôts en attente et retient, famille par famille, les `keep[famille]`
    mieux notés : découvertes et nouveautés ne se disputent pas la même coupure. Un titre noté sous
    `floor[famille]` n'est jamais retenu, même quota restant : il ne réserve pas son artiste, et le
    premier de chaque artiste ainsi écarté alors que le quota restait est marqué `sous_plancher`,
    pour le rapport. Un artiste n'entre qu'un titre à la fois, toutes familles confondues : son
    mieux noté (Release Radar, docs/recherches/2026-10-02-programmation.md §1)."""
    pending = _pending(conn)
    tids = [t for t in sorted(pending) if t in notes]
    scores = np.array([notes[t] for t in tids], dtype=np.float64)
    info = [pending[t] for t in tids]
    accepted = np.zeros(len(tids), dtype=bool)
    sous_plancher = np.zeros(len(tids), dtype=bool)
    left = dict(keep)
    taken: set[int] = set()
    below: set[int] = set()
    marked = dict.fromkeys(left, 0)
    for i in np.argsort(-scores, kind="stable"):
        family, artist = info[i]
        if left[family] == 0 or artist in taken:
            continue
        if scores[i] < floor[family]:
            # Compté une fois par artiste, et tant qu'une place restait : ce que l'attente aurait
            # retenu sans plancher.
            if artist not in below and marked[family] < left[family]:
                sous_plancher[i] = True
                marked[family] += 1
            below.add(artist)
            continue
        accepted[i] = True
        left[family] -= 1
        taken.add(artist)
    with conn:
        conn.execute("DELETE FROM notes")
        conn.executemany(
            "INSERT INTO notes VALUES (?, ?, ?, ?, ?)",
            [
                (t, modele_id, float(s), int(a), int(f))
                for t, s, a, f in zip(tids, scores, accepted, sous_plancher, strict=True)
            ],
        )


def attente(conn: sqlite3.Connection) -> Attente | None:
    row = conn.execute("SELECT COUNT(*), SUM(retenu), SUM(sous_plancher) FROM notes").fetchone()
    return None if not row[0] else Attente(int(row[0]), int(row[1]), int(row[2]))


def votes_count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM votes WHERE vote != 'passer'").fetchone()[0])


def votes_digest(conn: sqlite3.Connection) -> str:
    """Empreinte des exemples qui changent : les votes qui comptent (un vote corrigé la change
    comme un vote de plus, alors que leur nombre ne bouge pas) et les dépôts mesurés, le fond."""
    rows = conn.execute(
        "SELECT titre_id, type, vote FROM votes WHERE vote != 'passer' ORDER BY titre_id"
    ).fetchall()
    depots = conn.execute(
        "SELECT titre_id FROM titres JOIN empreintes USING (titre_id) "
        "WHERE provenance = 'depot' AND status = 'ok' ORDER BY titre_id"
    ).fetchall()
    payload = [[tuple(r) for r in rows], [r[0] for r in depots]]
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def entraine_sur(conn: sqlite3.Connection) -> str | None:
    """Empreinte des exemples vus par le dernier entraînement (None avant le premier)."""
    row = conn.execute("SELECT params FROM modeles ORDER BY modele_id DESC LIMIT 1").fetchone()
    return None if row is None else json.loads(row[0]).get("votes_digest")


@dataclass(frozen=True)
class RapportGout:
    modele_id: int
    promoted: bool
    verdict: str
    counts: dict[str, int]
    n_votes_unmeasured: int
    n_exam: int
    new_auc: float | None
    current_auc: float | None


def _decide(
    current: tuple[int, Pipeline] | None, new: float | None, cur: float | None
) -> str | None:
    """Raison du refus, ou None si le nouveau modèle est mis en service."""
    if current is None:
        return None
    if new is None or cur is None:
        return "comparaison impossible : l'examen n'a pas à la fois des « oui » et des « non »"
    if new < cur:
        return f"AUC d'examen {new:.3f} < {cur:.3f} (modèle en service)".replace(".", ",")
    return None


def entrainer(conn: sqlite3.Connection, models_dir: Path, cfg: GoutConfig, now: str) -> RapportGout:
    # Lue avant les exemples : un vote arrivé pendant l'entraînement relance le suivant.
    digest = votes_digest(conn)
    table = charger_empreintes(conn)
    labels = build_labels(conn, table, cfg.fenetre_examen)
    model = fit(table, labels.train, cfg)
    exam = labels.exam
    new_auc = auc(exam.labels, predict(model, table, exam.rows))
    current = en_service(conn, models_dir)
    cur_auc = None if current is None else auc(exam.labels, predict(current[1], table, exam.rows))
    refusal = _decide(current, new_auc, cur_auc)
    verdict = refusal or ("premier modèle" if current is None else "AUC d'examen au moins égale")
    params = {
        "c": cfg.c,
        "poids_fond": cfg.poids_fond,
        "embedding": MODEL_TAG,
        "sklearn": sklearn.__version__,
        "votes": labels.n_votes,
        "votes_digest": digest,
    }
    metrics = {
        "counts": labels.train.counts(),
        "exam": {"n": len(exam.rows), "auc": new_auc, "current_auc": cur_auc},
    }
    models_dir.mkdir(parents=True, exist_ok=True)
    with conn:
        modele_id = conn.execute(
            "INSERT INTO modeles (trained_at, file, promoted, verdict, params, metrics) "
            "VALUES (?, '', ?, ?, ?, ?)",
            (now, int(refusal is None), verdict, json.dumps(params), json.dumps(metrics)),
        ).lastrowid
        assert modele_id is not None
        file = f"modele-{modele_id:04d}.joblib"
        # Dans la transaction : si l'écriture du fichier échoue, la ligne n'existe pas.
        joblib.dump(model, models_dir / file)
        conn.execute("UPDATE modeles SET file = ? WHERE modele_id = ?", (file, modele_id))
    return RapportGout(
        modele_id=modele_id,
        promoted=refusal is None,
        verdict=verdict,
        counts=labels.train.counts(),
        n_votes_unmeasured=labels.n_votes_unmeasured,
        n_exam=len(exam.rows),
        new_auc=new_auc,
        current_auc=cur_auc,
    )


# Plis de la note hors échantillon des dépôts en attente.
PLIS = 5


def renoter(conn: sqlite3.Connection, models_dir: Path, cfg: GoutConfig) -> int | None:
    """Note les dépôts en attente, puis retient (`ecrire_notes`) ; renvoie le numéro du modèle en
    service, None s'il n'y en a pas.

    Un dépôt en attente est aussi un exemple du fond (radio/gout/exemples.py) : noté par le modèle
    qui l'a appris comme à rejeter, sa note baisserait. Chaque dépôt est donc noté hors
    échantillon, en `PLIS` plis sur `titre_id` : la même recette d'entraînement, sans les dépôts
    de son pli. Un pli qui n'a plus de négatif sans eux (au démarrage) est noté par le modèle en
    service. Le modèle en service reste celui que l'examen juge et que `notes.modele_id` nomme."""
    current = en_service(conn, models_dir)
    if current is None:
        return None
    modele_id, served = current
    table = charger_empreintes(conn)
    index = {int(t): i for i, t in enumerate(table.track_ids.tolist())}
    pending = [t for t in sorted(_pending(conn)) if t in index]
    notes: dict[int, float] = {}
    for k in range(PLIS):
        fold = [t for t in pending if t % PLIS == k]
        if not fold:
            continue
        model = served
        try:
            labels = build_labels(conn, table, cfg.fenetre_examen, exclure=frozenset(fold))
            model = fit(table, labels.train, cfg)
        except ExemplesManquantsError:
            pass
        rows = np.array([index[t] for t in fold], dtype=np.int64)
        notes.update(zip(fold, (float(s) for s in predict(model, table, rows)), strict=True))
    ecrire_notes(conn, modele_id, notes, cfg.retenus, cfg.planchers)
    return modele_id
