"""Synchronisation Plex → titres. Plex fait autorité ; la base en est le reflet.

Chaque titre de la section « Musique » devient un titre de provenance `bibliotheque`, avec son
artiste (nom normalisé, docs/conception.md §2). Un titre dont l'artiste, le titre, la durée ou le
fichier changent perd son empreinte : elle sera recalculée sur le nouveau fichier.
"""

import sqlite3
from dataclasses import dataclass

from radio.socle.artistes import artiste, cle_artiste
from radio.socle.noms import dedupe_key
from radio.sources.plex import PlexTrack


class BibliothequeVideError(Exception):
    """Plex n'a renvoyé aucun titre : on refuse d'effacer la bibliothèque connue."""


@dataclass(frozen=True)
class RapportBibliotheque:
    n_tracks: int
    n_added: int
    n_changed: int
    n_removed: int


def synchroniser_bibliotheque(
    conn: sqlite3.Connection, tracks: list[PlexTrack], now: str
) -> RapportBibliotheque:
    if not tracks:
        raise BibliothequeVideError("Plex returned no track")
    known = {
        str(r[0]): (str(r[1]), str(r[2]), r[3], r[4])
        for r in conn.execute(
            """
            SELECT t.plex_key, a.name_key, t.title, t.duration_s, t.file
            FROM titres t JOIN artistes a USING (artiste_id)
            WHERE t.provenance = 'bibliotheque'
            """
        )
    }
    incoming = {t.key: t for t in tracks}

    def shape(t: PlexTrack) -> tuple[str, str, float | None, str | None]:
        # L'artiste par sa clé : une autre écriture du même nom ne change pas le titre.
        return (
            cle_artiste(t.artist),
            t.title,
            None if t.duration_ms is None else t.duration_ms / 1000,
            t.file,
        )

    added = [t for t in tracks if t.key not in known]
    changed = [t for t in tracks if t.key in known and known[t.key] != shape(t)]
    removed = [k for k in known if k not in incoming]
    with conn:
        conn.executemany(
            "DELETE FROM titres WHERE provenance = 'bibliotheque' AND plex_key = ?",
            [(k,) for k in removed],
        )
        conn.executemany(
            "DELETE FROM empreintes WHERE titre_id = "
            "(SELECT titre_id FROM titres WHERE plex_key = ?)",
            [(t.key,) for t in changed],
        )
        for t in tracks:
            artist_id = artiste(conn, t.artist)
            conn.execute(
                """
                INSERT INTO titres (artiste_id, title, album, duration_s, dedupe_key, provenance,
                                    plex_key, plays, file, added_at)
                VALUES (?, ?, ?, ?, ?, 'bibliotheque', ?, ?, ?, ?)
                ON CONFLICT (plex_key) DO UPDATE SET
                    artiste_id = excluded.artiste_id, title = excluded.title,
                    album = excluded.album, duration_s = excluded.duration_s,
                    dedupe_key = excluded.dedupe_key, plays = excluded.plays,
                    file = excluded.file
                """,
                (
                    artist_id,
                    t.title,
                    t.album,
                    shape(t)[2],
                    dedupe_key(t.artist, t.title),
                    t.key,
                    t.plays,
                    t.file,
                    now,
                ),
            )
        conn.execute("DELETE FROM artistes WHERE artiste_id NOT IN (SELECT artiste_id FROM titres)")
    return RapportBibliotheque(len(tracks), len(added), len(changed), len(removed))
