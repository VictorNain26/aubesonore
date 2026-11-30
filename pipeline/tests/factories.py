"""Mini-bibliothèque et faux de la page de vote, partagés par les tests."""

import sqlite3
from pathlib import Path

import jwt

from radio.bibliotheque.synchro import synchroniser_bibliotheque
from radio.socle.db import connect
from radio.sources.plex import PlexTrack
from radio.votes.acces import HEADER

TOKEN = "bon-jeton"
OK = {HEADER: TOKEN}
AUDIO = b"ID3-mp3"


def verify(token: str) -> None:
    """Cloudflare Access : seul `OK` passe."""
    if token != TOKEN:
        raise jwt.InvalidTokenError("refusé")


def make_library(directory: Path) -> sqlite3.Connection:
    """M83 (titres « Midnight City », « For the Kids », « Wait »), Wire (« Mannequin ») et
    Obscure Band (« Demo », sans fichier)."""
    conn = connect(directory / "radio.db")
    synchroniser_bibliotheque(
        conn,
        [
            PlexTrack("1", "M83", "Midnight City", "Hurry Up", 243000, 10, "/m/1.flac"),
            PlexTrack(
                "2", "M83 feat. Susanne Sundfør", "For the Kids", "Junk", 280000, 3, "/m/2.flac"
            ),
            PlexTrack("3", "M83", "Wait", "Hurry Up", 343000, 0, "/m/3.flac"),
            PlexTrack("4", "Wire", "Mannequin", "Pink Flag", 157000, 1, "/m/4.flac"),
            PlexTrack("5", "Obscure Band", "Demo", "Tape", 100000, 7),
        ],
        "d1",
    )
    return conn


def depot_files(conn: sqlite3.Connection, root: Path) -> None:
    """Donne à chaque dépôt en attente un vrai fichier sous `root` (`AUDIO`, 7 octets)."""
    for (tid,) in conn.execute(
        "SELECT titre_id FROM titres WHERE provenance = 'depot' AND file IS NOT NULL"
    ).fetchall():
        folder = root / f"d{tid}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "titre.mp3").write_bytes(AUDIO)
        conn.execute(
            "UPDATE titres SET file = ? WHERE titre_id = ?", (str(folder / "titre.mp3"), tid)
        )
    conn.commit()
