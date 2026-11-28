"""Empreinte de chaque titre, lue dans son propre fichier : celui de la bibliothèque Plex, ou celui
du dépôt tant qu'il n'est ni publié ni effacé.

Un titre sans fichier attend ; un fichier illisible est compté et marqué `audio_rate`. Un titre de
la bibliothèque dont le fichier change perd son empreinte à la synchronisation
(`bibliotheque/synchro.py`), et elle est recalculée ici.
"""

import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import numpy.typing as npt

from radio.empreintes.effnet import MODEL_TAG, to_blob

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    def embed_file(self, path: Path) -> npt.NDArray[np.float32] | None: ...


@dataclass
class RapportEmpreintes:
    n_todo: int
    n_ok: int = 0
    n_audio_failed: int = 0
    n_missing: int = 0


def calculer_empreintes(
    conn: sqlite3.Connection, embedder: Embedder, now: str, batch: int = 20
) -> RapportEmpreintes:
    todo = conn.execute(
        """
        SELECT t.titre_id, t.file FROM titres t LEFT JOIN empreintes m USING (titre_id)
        WHERE m.titre_id IS NULL AND t.file IS NOT NULL ORDER BY t.titre_id
        """
    ).fetchall()
    rep = RapportEmpreintes(n_todo=len(todo))
    rows: list[tuple[object, ...]] = []

    def flush() -> None:
        with conn:
            conn.executemany("INSERT INTO empreintes VALUES (?, ?, ?, ?, ?)", rows)
        rows.clear()

    try:
        for i, (tid, file) in enumerate(todo, 1):
            if i % 100 == 0:
                logger.info("empreintes: %d/%d titres", i, len(todo))
            path = Path(str(file))
            if not path.is_file():
                rep.n_missing += 1  # Plex pas monté, dépôt effacé : retenté à la passe suivante
                continue
            vec = embedder.embed_file(path)
            if vec is None:
                rep.n_audio_failed += 1
                rows.append((tid, "audio_rate", None, MODEL_TAG, now))
            else:
                rep.n_ok += 1
                rows.append((tid, "ok", to_blob(vec), MODEL_TAG, now))
            if len(rows) >= batch:
                flush()
    finally:
        flush()
    return rep
