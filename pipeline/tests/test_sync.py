from pathlib import Path

import pytest

from radio.bibliotheque.synchro import (
    BibliothequeVideError,
    RapportBibliotheque,
    synchroniser_bibliotheque,
)
from radio.empreintes.effnet import MODEL_TAG
from radio.socle.db import connect
from radio.sources.plex import PlexTrack


def t(
    key: str,
    title: str = "T",
    plays: int = 0,
    duration: int | None = 200000,
    artist: str = "Wire",
    file: str | None = None,
) -> PlexTrack:
    return PlexTrack(key, artist, title, "Pink Flag", duration, plays, file or f"/m/{key}.flac")


def test_first_sync_adds_every_track_with_its_artist(tmp_path: Path) -> None:
    conn = connect(tmp_path / "db")
    rep = synchroniser_bibliotheque(
        conn, [t("1"), t("2"), t("3", artist="Wire feat. Someone")], "2026-09-24T00:00:00Z"
    )
    assert rep == RapportBibliotheque(n_tracks=3, n_added=3, n_changed=0, n_removed=0)
    rows = conn.execute(
        "SELECT plex_key, provenance, a.name_key FROM titres JOIN artistes a USING (artiste_id) "
        "ORDER BY plex_key"
    ).fetchall()
    # Deux écritures d'un même nom sont un même artiste.
    assert [tuple(r) for r in rows] == [
        ("1", "bibliotheque", "wire"),
        ("2", "bibliotheque", "wire"),
        ("3", "bibliotheque", "wire"),
    ]


def _measure(conn: object, keys: tuple[str, ...]) -> None:
    for key in keys:
        conn.execute(  # type: ignore[attr-defined]
            "INSERT INTO empreintes SELECT titre_id, 'audio_rate', NULL, ?, 'd' "
            "FROM titres WHERE plex_key = ?",
            (MODEL_TAG, key),
        )


def test_a_changed_track_loses_its_fingerprint_its_plays_follow(tmp_path: Path) -> None:
    conn = connect(tmp_path / "db")
    synchroniser_bibliotheque(conn, [t("1"), t("2"), t("3")], "d1")
    _measure(conn, ("1", "2", "3"))
    conn.commit()
    rep = synchroniser_bibliotheque(
        conn, [t("1", title="Autre"), t("2", plays=9), t("3", file="/m/new.flac")], "d2"
    )
    assert rep == RapportBibliotheque(n_tracks=3, n_added=0, n_changed=2, n_removed=0)
    measured = {
        str(r[0])
        for r in conn.execute("SELECT plex_key FROM titres JOIN empreintes USING (titre_id)")
    }
    # Un titre ou un fichier qui change se remesure ; des écoutes en plus, non.
    assert measured == {"2"}
    assert conn.execute("SELECT plays FROM titres WHERE plex_key = '2'").fetchone()[0] == 9


def test_two_spellings_of_one_artist_change_nothing(tmp_path: Path) -> None:
    # « Beyoncé » sur un album, « Beyonce » sur l'autre : un même artiste, enregistré sous la
    # première écriture. La seconde ne doit pas faire remesurer ses titres à chaque passe.
    conn = connect(tmp_path / "db")
    tracks = [t("1", artist="Beyoncé"), t("2", artist="Beyonce"), t("3", artist="BEYONCE")]
    synchroniser_bibliotheque(conn, tracks, "d1")
    _measure(conn, ("1", "2", "3"))
    conn.commit()
    rep = synchroniser_bibliotheque(conn, tracks, "d2")
    assert rep.n_changed == 0
    assert conn.execute("SELECT COUNT(*) FROM empreintes").fetchone()[0] == 3


def test_a_removed_track_takes_its_fingerprint_and_lone_artist_with_it(tmp_path: Path) -> None:
    conn = connect(tmp_path / "db")
    synchroniser_bibliotheque(conn, [t("1"), t("2", artist="Gone")], "d1")
    _measure(conn, ("2",))
    conn.commit()
    rep = synchroniser_bibliotheque(conn, [t("1")], "d2")
    assert rep.n_removed == 1
    assert conn.execute("SELECT COUNT(*) FROM empreintes").fetchone()[0] == 0
    assert [r[0] for r in conn.execute("SELECT name FROM artistes")] == ["Wire"]


def test_empty_library_refused_and_nothing_written(tmp_path: Path) -> None:
    conn = connect(tmp_path / "db")
    synchroniser_bibliotheque(conn, [t("1")], "d1")
    with pytest.raises(BibliothequeVideError):
        synchroniser_bibliotheque(conn, [], "d2")
    assert conn.execute("SELECT COUNT(*) FROM titres").fetchone()[0] == 1
