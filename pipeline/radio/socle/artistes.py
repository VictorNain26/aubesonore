"""Les artistes : un par nom normalisé, quelle que soit la provenance de leurs titres."""

import sqlite3

from radio.socle.noms import normalize


def artiste(conn: sqlite3.Connection, name: str) -> int:
    """L'artiste de ce nom, créé au besoin ; deux écritures d'un même nom sont un même artiste."""
    key = normalize(name) or name.strip().casefold()
    conn.execute(
        "INSERT INTO artistes (name, name_key) VALUES (?, ?) ON CONFLICT (name_key) DO NOTHING",
        (name.strip(), key),
    )
    row = conn.execute("SELECT artiste_id FROM artistes WHERE name_key = ?", (key,)).fetchone()
    return int(row[0])
