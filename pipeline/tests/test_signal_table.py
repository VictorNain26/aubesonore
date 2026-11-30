import sqlite3
from pathlib import Path

import numpy as np

from radio.empreintes.effnet import DIM, MODEL_TAG, to_blob
from radio.empreintes.table import charger_empreintes
from tests.factories import make_library
from tests.model_factory import add_depot

VEC = np.full(DIM, 1 / np.sqrt(DIM), dtype=np.float32)


def build(tmp_path: Path) -> sqlite3.Connection:
    conn = make_library(tmp_path)
    (lib,) = conn.execute("SELECT titre_id FROM titres WHERE plex_key = '1'").fetchone()
    add_depot(conn, 900001, 7, "Heartbeats")
    add_depot(conn, 900002, 7, "Silent Shout")
    add_depot(conn, 900003, 7, "Pass This On")
    conn.executemany(
        "INSERT INTO empreintes VALUES (?, ?, ?, ?, 'd')",
        [
            (lib, "ok", to_blob(VEC), MODEL_TAG),
            (900001, "ok", to_blob(VEC), MODEL_TAG),
            (900002, "audio_rate", None, MODEL_TAG),
            (900003, "ok", to_blob(VEC), "old-model"),
        ],
    )
    conn.commit()
    return conn


def test_load_signals_keeps_measured_tracks_of_the_current_model(tmp_path: Path) -> None:
    conn = build(tmp_path)
    (lib, artist) = conn.execute(
        "SELECT titre_id, artiste_id FROM titres WHERE plex_key = '1'"
    ).fetchone()
    t = charger_empreintes(conn)
    assert t.track_ids.tolist() == [lib, 900001]
    assert t.provenances == ["bibliotheque", "depot"]
    assert t.artist_ids.tolist() == [artist, 7]
    assert np.array_equal(t.audio, np.stack([VEC] * 2))
