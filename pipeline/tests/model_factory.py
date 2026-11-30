"""Base de démonstration du modèle : le goût est la direction LIKED de l'empreinte.

Bibliothèque (artistes 1000+, titres 100000+) et dépôts « aimés » (artistes 2000+) pointent vers
LIKED (6 écarts-types, pour des tests stables) ; dépôts « rejetés » (3000+) et fond (4000+, déjà
traités : sans fichier) vers DISLIKED. Le titre k de l'artiste a est le titre a * 100 + k. Le bruit
est confiné aux 16 premières dimensions : sur 1280 dimensions, StandardScaler ramènerait sinon les
dimensions de pur bruit à variance unitaire et noierait les 2 dimensions du signal.
"""

import sqlite3
from pathlib import Path

import numpy as np

from radio.empreintes.effnet import DIM, MODEL_TAG, to_blob
from radio.socle.config import GoutConfig
from radio.socle.db import connect

NOW = "2026-09-25T00:00:00+00:00"
NO_FLOOR = GoutConfig().planchers
LIKED = np.eye(DIM, dtype=np.float32)[0]
DISLIKED = np.eye(DIM, dtype=np.float32)[1]


def add_artist(conn: sqlite3.Connection, artiste_id: int, name: str) -> None:
    conn.execute(
        "INSERT INTO artistes VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
        (artiste_id, name, name.casefold()),
    )


def add_depot(
    conn: sqlite3.Connection,
    tid: int,
    artiste_id: int,
    title: str,
    *,
    famille: str = "decouvertes",
    file: str | None = "/depots/x.flac",
    isrc: str | None = None,
) -> None:
    add_artist(conn, artiste_id, f"Art {artiste_id}")
    conn.execute(
        "INSERT INTO titres (titre_id, artiste_id, title, isrc, dedupe_key, provenance, depot, "
        "famille, file, added_at) VALUES (?, ?, ?, ?, ?, 'depot', ?, ?, ?, ?)",
        (
            tid,
            artiste_id,
            title,
            isrc,
            f"art {artiste_id}|{title.casefold()}",
            f"d{tid}",
            famille,
            file,
            NOW,
        ),
    )


def make_model_db(
    directory: Path, n_artists: int = 12, per_artist: int = 4, seed: int = 0
) -> sqlite3.Connection:
    rng = np.random.default_rng(seed)
    conn = connect(directory / "radio.db")
    for a in range(n_artists):
        aid = 1000 + a
        add_artist(conn, aid, f"Lib {a}")
        for k in range(per_artist):
            conn.execute(
                "INSERT INTO titres (titre_id, artiste_id, title, dedupe_key, provenance, "
                "plex_key, plays, file, added_at) VALUES (?, ?, ?, ?, 'bibliotheque', ?, ?, ?, ?)",
                (
                    100000 + 10 * a + k,
                    aid,
                    f"Chanson {k}",
                    f"lib {a}|chanson {k}",
                    f"p{a}-{k}",
                    int(rng.integers(0, 20)),
                    f"/media/plex/Musique/{a}-{k}.flac",
                    NOW,
                ),
            )
    for base in (2000, 3000, 4000):
        for a in range(n_artists):
            aid = base + a
            for k in range(per_artist):
                add_depot(
                    conn, aid * 100 + k, aid, f"Titre {k}", file=None if base == 4000 else "/d/x"
                )
    for tid, aid, provenance in conn.execute(
        "SELECT titre_id, artiste_id, provenance FROM titres"
    ).fetchall():
        liked = provenance == "bibliotheque" or 2000 <= aid < 3000
        noise = np.zeros(DIM)
        noise[:16] = rng.normal(size=16)
        v = 6 * (LIKED if liked else DISLIKED) + noise
        blob = to_blob((v / np.linalg.norm(v)).astype(np.float32))
        conn.execute(
            "INSERT INTO empreintes VALUES (?, 'ok', ?, ?, ?)", (tid, blob, MODEL_TAG, NOW)
        )
    conn.commit()
    return conn


def add_vote(
    conn: sqlite3.Connection,
    track_id: int,
    kind: str,
    vote: str,
    at: str = "2026-09-24T12:00:00+00:00",
) -> None:
    conn.execute("INSERT INTO votes VALUES (?, ?, ?, ?)", (track_id, kind, vote, at))
    conn.commit()


def serve_scores(conn: sqlite3.Connection) -> None:
    """Un modèle promu et des notes exactes en binaire pour les dépôts en attente, aimés et
    rejetés (le fond 4000+ n'a plus de fichier : il n'attend plus).

    Aimé k -> 0,5 + 0,0625(k+1) (retenu), rejeté k -> 0,5 - 0,0625(k+1). Coupure 0,5625 : les
    plus incertains sont les k = 0.
    """
    conn.execute(
        "INSERT INTO modeles VALUES (1, 'd', 'modele-0001.joblib', 1, 'premier modèle', "
        "'{\"votes\": 0}', '{}')"
    )
    rows = conn.execute(
        "SELECT titre_id, artiste_id FROM titres WHERE provenance = 'depot' AND file IS NOT NULL"
    ).fetchall()
    for tid, aid in rows:
        step = 0.0625 * (tid % 100 + 1)
        score = 0.5 + step if aid < 3000 else 0.5 - step
        conn.execute(
            "INSERT INTO notes (titre_id, modele_id, score, retenu) VALUES (?, 1, ?, ?)",
            (tid, score, int(score >= 0.5)),
        )
    conn.commit()


def as_news(conn: sqlite3.Connection, low: int, high: int = 10**9) -> None:
    """Les dépôts `low` à `high` deviennent des nouveautés."""
    conn.execute(
        "UPDATE titres SET famille = 'nouveautes' WHERE provenance = 'depot' "
        "AND titre_id BETWEEN ? AND ?",
        (low, high),
    )
    conn.commit()
