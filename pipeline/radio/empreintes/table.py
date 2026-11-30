"""Empreintes de tous les titres mesurés, bibliothèque et dépôts."""

import sqlite3
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from radio.empreintes.effnet import DIM, MODEL_TAG, from_blob


@dataclass(frozen=True)
class TableEmpreintes:
    track_ids: npt.NDArray[np.int64]
    artist_ids: npt.NDArray[np.int64]
    provenances: list[str]
    audio: npt.NDArray[np.float32]


def charger_empreintes(conn: sqlite3.Connection) -> TableEmpreintes:
    rows = conn.execute(
        """
        SELECT t.titre_id, t.artiste_id, t.provenance, m.embedding
        FROM titres t JOIN empreintes m USING (titre_id)
        WHERE m.status = 'ok' AND m.model = ? ORDER BY t.titre_id
        """,
        (MODEL_TAG,),
    ).fetchall()
    audio = np.zeros((len(rows), DIM), dtype=np.float32)
    for i, r in enumerate(rows):
        audio[i] = from_blob(r[3])
    return TableEmpreintes(
        track_ids=np.array([r[0] for r in rows], dtype=np.int64),
        artist_ids=np.array([r[1] for r in rows], dtype=np.int64),
        provenances=[str(r[2]) for r in rows],
        audio=audio,
    )
