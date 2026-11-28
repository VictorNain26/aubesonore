"""L'accueil des dépôts, sur de vrais fichiers audio faits par ffmpeg, jusqu'à l'antenne."""

import json
import os
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
import pytest
from typer.testing import CliRunner

import radio.commandes as commandes
import radio.depots.accueil as accueil_mod
from radio.antenne.publication import tenir_antenne
from radio.depots.accueil import accueillir_depots
from radio.socle.config import AntenneConfig, DepotsConfig, GoutConfig, GrilleConfig, Settings
from radio.socle.db import connect
from radio.socle.media import read_tags
from radio.sources.plex import PlexTrack
from tests.factories import make_library
from tests.test_antenne import FakeStation

CFG = DepotsConfig()
NOW = "2026-11-28T12:00:00+00:00"
TOOLS = all(shutil.which(t) for t in ("ffmpeg", "ffprobe"))
pytestmark = pytest.mark.skipif(not TOOLS, reason="ffmpeg requis")


@pytest.fixture(autouse=True)
def _copies_finished(monkeypatch: pytest.MonkeyPatch) -> None:
    """Les fichiers des tests viennent d'être écrits : sans cela, l'accueil les croirait encore en
    cours de copie (test_a_depot_still_being_copied_waits le vérifie à part). Une attente négative
    et non nulle : la date d'un fichier tout juste écrit peut dépasser `time.time()` d'une fraction
    de seconde, ce qui le ferait passer pour encore en copie."""
    monkeypatch.setattr(accueil_mod, "ATTENTE_COPIE_S", -3600)


def _audio(
    path: Path,
    seconds: float = 70,
    *,
    codec: list[str] | None = None,
    **tags: str,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = [arg for k, v in tags.items() for arg in ("-metadata", f"{k}={v}")]
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=f=330:r=44100:d={seconds}",
            *(codec or []),
            *meta,
            str(path),
        ],
        check=True,
    )
    return path


def _fiche(folder: Path, **values: Any) -> None:
    (folder / "fiche.json").write_text(json.dumps(values), encoding="utf-8")


def _refused(root: Path, depot: str) -> str:
    return (root / "refuses" / depot / "raison.txt").read_text(encoding="utf-8").strip()


def _rows(conn: Any) -> list[tuple[Any, ...]]:
    return [
        tuple(r)
        for r in conn.execute(
            "SELECT t.depot, a.name, t.title, t.album, t.isrc, t.famille, t.licence, "
            "round(t.duration_s) FROM titres t JOIN artistes a USING (artiste_id) "
            "WHERE provenance = 'depot' ORDER BY depot"
        )
    ]


def test_a_depot_is_read_from_its_tags_or_its_fiche(tmp_path: Path) -> None:
    root = tmp_path / "depots"
    _audio(root / "a1" / "titre.flac", artist="Molly Nilsson", title="1995", ISRC="SE-ABC-26-00001")
    _audio(root / "b2" / "x.wav", artist="Ignoré", title="Ignoré")
    _fiche(
        root / "b2",
        artiste="Bodega",
        titre="Doers",
        album="Endless Scroll",
        famille="nouveautes",
        licence={"version": "1", "acceptee_le": "2026-11-28"},
    )
    conn = connect(tmp_path / "radio.db")

    rep = accueillir_depots(conn, root, CFG, NOW)

    assert (rep.n_seen, rep.n_added, rep.refused.total()) == (2, 2, 0)
    assert _rows(conn) == [
        ("a1", "Molly Nilsson", "1995", "", "SEABC2600001", "decouvertes", None, 70.0),
        (
            "b2",
            "Bodega",
            "Doers",
            "Endless Scroll",
            None,
            "nouveautes",
            '{"version": "1", "acceptee_le": "2026-11-28"}',
            70.0,
        ),
    ]
    files = [r[0] for r in conn.execute("SELECT file FROM titres ORDER BY depot")]
    assert files == [str(root / "a1" / "titre.flac"), str(root / "b2" / "x.wav")]
    # Un dépôt accueilli n'est plus « nouveau » à la passe suivante.
    assert accueillir_depots(conn, root, CFG, NOW).n_seen == 0


@pytest.mark.parametrize(
    ("make", "reason"),
    [
        (lambda d: _audio(d / "t.flac", 5, artist="A", title="T"), "durée"),
        (lambda d: _audio(d / "t.flac", 1300, artist="A", title="T"), "durée"),
        (
            lambda d: _audio(
                d / "t.mp3", codec=["-c:a", "libmp3lame", "-b:a", "128k"], artist="A", title="T"
            ),
            "débit",
        ),
        (lambda d: _audio(d / "t.flac"), "artiste ou titre manquant"),
        (
            lambda d: (_audio(d / "t.flac", artist="A", title="T"), _fiche(d, declaration_ia=True)),
            "déclaré généré par IA",
        ),
        (
            # Un formulaire envoie souvent « true » en texte : ce n'est pas une déclaration claire.
            lambda d: (
                _audio(d / "t.flac", artist="A", title="T"),
                _fiche(d, declaration_ia="true"),
            ),
            "fiche : declaration_ia n'est pas un booléen",
        ),
        (
            lambda d: (_audio(d / "t.flac", artist="A", title="T"), _fiche(d, famille="fond")),
            "famille inconnue",
        ),
        (
            lambda d: (_audio(d / "t.flac", artist="A", title="T"), _fiche(d, titre=3)),
            "fiche : titre n'est pas un texte",
        ),
        (
            lambda d: (
                _audio(d / "t.flac", artist="A", title="T"),
                (d / "fiche.json").write_text("{pas du json"),
            ),
            "fiche illisible",
        ),
        (
            lambda d: (_audio(d / "a.flac", artist="A", title="T"), _audio(d / "b.flac")),
            "un fichier audio attendu, 2 trouvés",
        ),
        (
            lambda d: (d.mkdir(parents=True), (d / "notes.txt").write_text("x")),
            "un fichier audio attendu, 0 trouvés",
        ),
        (
            lambda d: (d.mkdir(parents=True), (d / "t.mp3").write_bytes(b"pas de l'audio")),
            "fichier illisible",
        ),
    ],
)
def test_a_refused_depot_goes_to_refuses_with_its_reason(
    tmp_path: Path, make: Any, reason: str
) -> None:
    root = tmp_path / "depots"
    make(root / "x9")
    conn = connect(tmp_path / "radio.db")
    rep = accueillir_depots(conn, root, CFG, NOW)
    assert (rep.n_added, dict(rep.refused)) == (0, {reason: 1})
    assert not (root / "x9").exists()
    assert _refused(root, "x9") == reason
    assert conn.execute("SELECT COUNT(*) FROM titres").fetchone()[0] == 0


@pytest.mark.parametrize(
    "playlist",
    [
        # ffmpeg devine le format au contenu : une liste ffconcat déguisée en MP3 lui ferait lire
        # un autre fichier, et une liste HLS ouvrir une URL.
        "ffconcat version 1.0\nfile 'cache.dat'\n",
        "#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10,\nhttp://127.0.0.1:9/x.ts\n#EXT-X-ENDLIST\n",
    ],
)
def test_a_playlist_disguised_as_audio_is_refused(tmp_path: Path, playlist: str) -> None:
    root = tmp_path / "depots"
    _audio(root / "x9" / "cache.dat", codec=["-f", "wav"], artist="A", title="T")
    (root / "x9" / "t.mp3").write_text(playlist, encoding="utf-8")
    conn = connect(tmp_path / "radio.db")
    rep = accueillir_depots(conn, root, CFG, NOW)
    assert (rep.n_added, rep.refused.total()) == (0, 1)
    assert _refused(root, "x9") in ("format", "fichier illisible")


def test_a_depot_still_being_copied_waits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Un gros FLAC encore en cours de copie paraîtrait illisible ou trop court : il n'est jugé
    # qu'une fois sa copie finie depuis ATTENTE_COPIE_S, sinon il serait refusé pour de bon.
    monkeypatch.setattr(accueil_mod, "ATTENTE_COPIE_S", 600)
    root = tmp_path / "depots"
    old = _audio(root / "a1" / "t.flac", artist="A", title="T")
    _audio(root / "b2" / "t.flac", artist="B", title="U")
    _fiche(root / "b2", titre="U")  # écrite à l'instant : le dépôt b2 est encore en cours
    past = time.time() - 3600
    os.utime(old, (past, past))
    os.utime(root / "a1", (past, past))
    conn = connect(tmp_path / "radio.db")
    rep = accueillir_depots(conn, root, CFG, NOW)
    assert (rep.n_added, rep.n_waiting, rep.refused.total()) == (1, 1, 0)
    assert (root / "b2" / "t.flac").exists()  # ni jugé, ni déplacé
    assert [r[0] for r in conn.execute("SELECT depot FROM titres")] == ["a1"]


def test_a_too_big_file_is_refused(tmp_path: Path) -> None:
    root = tmp_path / "depots"
    _audio(root / "x9" / "t.wav", artist="A", title="T")  # 70 s en PCM : environ 6 Mo
    conn = connect(tmp_path / "radio.db")
    rep = accueillir_depots(conn, root, DepotsConfig(taille_max_mo=1), NOW)
    assert dict(rep.refused) == {"fichier trop gros": 1}


def test_a_duplicate_is_refused_by_isrc_or_by_key(tmp_path: Path) -> None:
    root = tmp_path / "depots"
    conn = make_library(tmp_path)
    _audio(root / "a1" / "t.flac", artist="Bodega", title="Doers", ISRC="USABC2600001")
    assert accueillir_depots(conn, root, CFG, NOW).n_added == 1
    # Même ISRC sous un autre titre ; même titre sous une autre version ; un titre de la
    # bibliothèque Plex.
    _audio(root / "b2" / "t.flac", artist="Bodega", title="Autre", ISRC="USABC2600001")
    _audio(root / "c3" / "t.flac", artist="Bodega", title="Doers (Remastered 2026)")
    _audio(root / "d4" / "t.flac", artist="M83", title="Midnight City")
    rep = accueillir_depots(conn, root, CFG, NOW)
    assert (rep.n_added, dict(rep.refused)) == (0, {"doublon": 3})
    assert {_refused(root, d) for d in ("b2", "c3", "d4")} == {"doublon"}


def test_hidden_folders_and_the_refused_ones_are_never_read(tmp_path: Path) -> None:
    root = tmp_path / "depots"
    _audio(root / ".en-cours" / "t.flac", artist="A", title="T")  # un envoi pas fini
    _audio(root / "refuses" / "z" / "t.flac", artist="A", title="T")
    conn = connect(tmp_path / "radio.db")
    assert accueillir_depots(conn, root, CFG, NOW).n_seen == 0


@pytest.mark.skipif(not shutil.which("rsgain"), reason="rsgain requis")
def test_a_depot_goes_from_its_folder_to_the_antenna(tmp_path: Path) -> None:
    # Bout en bout : le dossier déposé, son accueil, sa note de retenu (ce que `gout` écrit), sa
    # publication sur la station ; l'audio effacé, la fiche gardée, les balises de la fiche dans
    # la copie d'antenne.
    root = tmp_path / "depots"
    _audio(root / "a1" / "titre.flac", artist="Mauvais", title="Nom", ISRC="FRZ039800212")
    _fiche(root / "a1", artiste="Bodega", titre="Doers", licence={"version": "1"})
    conn = connect(tmp_path / "radio.db")
    assert accueillir_depots(conn, root, CFG, NOW).n_added == 1
    (tid,) = conn.execute("SELECT titre_id FROM titres").fetchone()
    conn.execute("INSERT INTO modeles VALUES (1, 'd', 'f', 1, 'v', '{}', '{}')")
    conn.execute("INSERT INTO notes VALUES (?, 1, 0.9, 1, 0)", (tid,))
    conn.commit()
    station = FakeStation()

    rep = tenir_antenne(
        conn,
        station,
        AntenneConfig(),
        GrilleConfig(),
        PurePosixPath("/media/plex/Musique"),
        Path(str(shutil.which("rsgain"))),
        np.random.default_rng(0),
        datetime(2026, 11, 29, tzinfo=UTC),
        gout=GoutConfig(),
    )

    assert (rep.n_published, rep.errors) == (1, [])
    assert [(m.path) for m in station.media] == [f"antenne/{tid}.mp3"]
    row = conn.execute("SELECT categorie, path FROM antenne WHERE titre_id = ?", (tid,)).fetchone()
    assert tuple(row) == ("decouvertes", f"antenne/{tid}.mp3")
    assert not (root / "a1" / "titre.flac").exists() and (root / "a1" / "fiche.json").exists()
    copy = tmp_path / "copie.mp3"
    copy.write_bytes(station.blobs[station.media[0].id])
    tags = read_tags(copy)
    assert (tags["artist"], tags["title"], tags["tsrc"]) == ("Bodega", "Doers", "FRZ039800212")


def test_the_depots_command_reports_what_it_took_and_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "editorial.toml").write_text("")
    settings = Settings(
        _env_file=None,
        RADIO_DATA_DIR=tmp_path / "data",
        RADIO_CONFIG_DIR=cfg,
        RADIO_DEPOTS_DIR=tmp_path / "recus",
    )
    monkeypatch.setattr(commandes.commun, "_settings", lambda: settings)
    _audio(tmp_path / "recus" / "a1" / "t.flac", artist="A", title="T")
    _audio(tmp_path / "recus" / "b2" / "t.flac", 5, artist="B", title="T")
    res = CliRunner().invoke(commandes.app, ["depots"])
    assert res.exit_code == 0, res.output
    assert "Dépôts : 2 nouveaux → 1 accueillis, 1 refusés (durée 1)" in res.output
    with connect(settings.db_path) as conn:
        counts = conn.execute("SELECT counts FROM rapports WHERE stage = 'depots'").fetchone()[0]
    assert json.loads(counts) == {
        "vus": 2,
        "accueillis": 1,
        "refusés": 1,
        "en cours de copie": 0,
    }


def test_a_library_title_never_needs_a_depot(tmp_path: Path) -> None:
    # La bibliothèque et les dépôts ne partagent que les artistes : un artiste de Plex qui dépose
    # un nouveau titre garde un seul artiste en base.
    from radio.bibliotheque.synchro import synchroniser_bibliotheque

    conn = connect(tmp_path / "radio.db")
    synchroniser_bibliotheque(conn, [PlexTrack("1", "Bodega", "Doers", "E", 200000, 0)], NOW)
    root = tmp_path / "depots"
    _audio(root / "a1" / "t.flac", artist="BODEGA", title="Nouveau")
    assert accueillir_depots(conn, root, CFG, NOW).n_added == 1
    assert conn.execute("SELECT COUNT(*) FROM artistes").fetchone()[0] == 1
