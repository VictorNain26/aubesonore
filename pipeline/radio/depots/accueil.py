"""L'accueil des dépôts (docs/conception.md §3) : un dossier par dépôt, reçu avec l'accord de son
artiste, qui contient un fichier audio et, au besoin, sa fiche.

    depots/<id>/titre.flac
    depots/<id>/fiche.json   (facultatif : artiste, titre, album, isrc, credits, famille,
                              licence {version, acceptee_le}, declaration_ia)

Les valeurs de la fiche l'emportent sur les balises du fichier. Un dépôt refusé part dans
`depots/refuses/<id>/`, avec sa raison dans `raison.txt` ; il n'entre jamais en base. Un dépôt
accepté devient un titre de provenance `depot`, noté par `gout`, puis publié ou effacé par
`antenne`. L'audio n'est analysé que par ffprobe et ffmpeg, avec un délai (`socle/media.py`).
"""

import json
import shutil
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from radio.socle.artistes import artiste
from radio.socle.config import DepotsConfig
from radio.socle.media import AUDIO_CONTAINERS, ToolError, isrc_of, probe, read_tags
from radio.socle.noms import dedupe_key

REFUSES = "refuses"
FICHE = "fiche.json"
FAMILLES = ("nouveautes", "decouvertes")
AUDIO = frozenset({".mp3", ".flac", ".wav", ".aif", ".aiff", ".ogg", ".opus", ".m4a"})
# Un dépôt dont un fichier a bougé depuis moins longtemps est peut-être encore en cours de copie :
# il paraîtrait illisible ou trop court, et serait refusé pour de bon. Il attend la passe suivante.
ATTENTE_COPIE_S = 600


@dataclass
class RapportDepots:
    n_seen: int = 0
    n_added: int = 0
    n_waiting: int = 0
    refused: Counter[str] = field(default_factory=Counter)


def _en_copie(folder: Path) -> bool:
    limit = time.time() - ATTENTE_COPIE_S
    return any(p.stat().st_mtime > limit for p in (folder, *folder.iterdir()))


class _Refus(Exception):
    pass


def _fiche(folder: Path) -> dict[str, Any]:
    path = folder / FICHE
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise _Refus("fiche illisible") from None
    if not isinstance(data, dict):
        raise _Refus("fiche illisible")
    return data


def _text(fiche: dict[str, Any], key: str, tags: dict[str, str], tag: str) -> str:
    value = fiche.get(key)
    if value is not None and not isinstance(value, str):
        raise _Refus(f"fiche : {key} n'est pas un texte")
    return (value or tags.get(tag, "")).strip()


def _accueillir(conn: sqlite3.Connection, folder: Path, cfg: DepotsConfig, now: str) -> None:
    audio = [
        p
        for p in folder.iterdir()
        if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in AUDIO
    ]
    if len(audio) != 1:
        raise _Refus(f"un fichier audio attendu, {len(audio)} trouvés")
    file = audio[0]
    if file.stat().st_size > cfg.taille_max_mo * 1_000_000:
        raise _Refus("fichier trop gros")
    fiche = _fiche(folder)
    declared = fiche.get("declaration_ia")
    if declared is not None and not isinstance(declared, bool):
        # « true » ou « oui » en texte : une déclaration ambiguë, qu'on ne devine pas.
        raise _Refus("fiche : declaration_ia n'est pas un booléen")
    if declared is True:
        raise _Refus("déclaré généré par IA")
    try:
        p = probe(file)
        # Avant toute autre lecture : un conteneur hors liste peut être une liste HLS ou ffconcat
        # déguisée, qui ferait ouvrir une URL ou lire un autre fichier (socle/media.py).
        if p.container not in AUDIO_CONTAINERS:
            raise _Refus("format")
        tags = read_tags(file)
    except ToolError:
        raise _Refus("fichier illisible") from None
    if not p.codec:
        raise _Refus("format inconnu")
    if not cfg.duree_min_s <= p.duration_s <= cfg.duree_max_s:
        raise _Refus("durée")
    if p.codec == "mp3" and (p.kbps is None or p.kbps < cfg.debit_mp3_min_kbps):
        raise _Refus("débit")
    artist = _text(fiche, "artiste", tags, "artist")
    title = _text(fiche, "titre", tags, "title")
    album = _text(fiche, "album", tags, "album")
    if not artist or not title:
        raise _Refus("artiste ou titre manquant")
    raw_isrc = fiche.get("isrc")
    isrc = isrc_of({"isrc": raw_isrc}) if isinstance(raw_isrc, str) else isrc_of(tags)
    famille = fiche.get("famille", "decouvertes")
    if famille not in FAMILLES:
        raise _Refus("famille inconnue")
    key = dedupe_key(artist, title)
    if conn.execute("SELECT 1 FROM titres WHERE dedupe_key = ?", (key,)).fetchone():
        raise _Refus("doublon")
    if isrc and conn.execute("SELECT 1 FROM titres WHERE isrc = ?", (isrc,)).fetchone():
        raise _Refus("doublon")
    licence = fiche.get("licence")
    with conn:
        conn.execute(
            """
            INSERT INTO titres (artiste_id, title, album, isrc, duration_s, dedupe_key,
                                provenance, depot, famille, licence, file, added_at)
            VALUES (?, ?, ?, ?, ?, ?, 'depot', ?, ?, ?, ?, ?)
            """,
            (
                artiste(conn, artist),
                title,
                album,
                isrc,
                p.duration_s,
                key,
                folder.name,
                famille,
                None if licence is None else json.dumps(licence, ensure_ascii=False),
                str(file),
                now,
            ),
        )


def _refuser(folder: Path, reason: str) -> None:
    dest = folder.parent / REFUSES / folder.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.move(str(folder), str(dest))
    (dest / "raison.txt").write_text(reason + "\n", encoding="utf-8")


def accueillir_depots(
    conn: sqlite3.Connection, root: Path, cfg: DepotsConfig, now: str
) -> RapportDepots:
    root.mkdir(parents=True, exist_ok=True)
    known = {str(r[0]) for r in conn.execute("SELECT depot FROM titres WHERE depot IS NOT NULL")}
    rep = RapportDepots()
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or folder.name == REFUSES or folder.name.startswith("."):
            continue
        if folder.name in known:
            continue  # déjà accueilli : il attend sa note ou sa publication
        if _en_copie(folder):
            rep.n_waiting += 1
            continue
        rep.n_seen += 1
        try:
            _accueillir(conn, folder, cfg, now)
        except _Refus as e:
            rep.refused[str(e)] += 1
            _refuser(folder, str(e))
            continue
        rep.n_added += 1
    return rep
