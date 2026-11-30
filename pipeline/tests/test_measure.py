import sqlite3
from pathlib import Path

import numpy as np
import numpy.typing as npt

from radio.empreintes.calcul import calculer_empreintes
from radio.empreintes.effnet import DIM, MODEL_TAG, from_blob
from radio.socle.db import connect
from tests.model_factory import add_depot

VEC = np.full(DIM, 1 / np.sqrt(DIM), dtype=np.float32)


class FakeEmbedder:
    """Lit le premier octet du fichier : `x` est illisible, le reste donne VEC."""

    def __init__(self) -> None:
        self.paths: list[Path] = []

    def embed_file(self, path: Path) -> npt.NDArray[np.float32] | None:
        self.paths.append(path)
        return None if path.read_bytes()[:1] == b"x" else VEC


def db(tmp_path: Path, files: dict[int, bytes | None]) -> sqlite3.Connection:
    """Un dépôt par entrée : son fichier écrit (contenu donné), absent (None) ou sans fichier
    en base (clé négative)."""
    conn = connect(tmp_path / "radio.db")
    for tid, content in files.items():
        path = tmp_path / f"{abs(tid)}.flac"
        if content is not None:
            path.write_bytes(content)
        add_depot(conn, abs(tid), 1, f"T{abs(tid)}", file=None if tid < 0 else str(path))
    conn.commit()
    return conn


def rows(conn: sqlite3.Connection) -> dict[int, str]:
    return {r["titre_id"]: r["status"] for r in conn.execute("SELECT * FROM empreintes")}


def test_each_file_is_measured_once_from_its_own_path(tmp_path: Path) -> None:
    conn = db(tmp_path, {1: b"ok", 2: b"x", 3: None, -4: None})
    emb = FakeEmbedder()
    rep = calculer_empreintes(conn, emb, "d")
    # 3 titres ont un fichier en base ; l'absent sur disque attend la passe suivante.
    assert (rep.n_todo, rep.n_ok, rep.n_audio_failed, rep.n_missing) == (3, 1, 1, 1)
    assert rows(conn) == {1: "ok", 2: "audio_rate"}
    b, model = conn.execute("SELECT embedding, model FROM empreintes WHERE titre_id = 1").fetchone()
    assert np.array_equal(from_blob(b), VEC) and model == MODEL_TAG
    assert emb.paths == [tmp_path / "1.flac", tmp_path / "2.flac"]

    (tmp_path / "3.flac").write_bytes(b"ok")
    rep = calculer_empreintes(conn, emb, "d2")
    assert (rep.n_todo, rep.n_ok) == (1, 1)
    assert rows(conn)[3] == "ok"


def test_work_is_kept_in_small_batches(tmp_path: Path) -> None:
    conn = db(tmp_path, {i: b"ok" for i in range(1, 6)})
    rep = calculer_empreintes(conn, FakeEmbedder(), "d", batch=2)
    assert rep.n_ok == 5 and len(rows(conn)) == 5
