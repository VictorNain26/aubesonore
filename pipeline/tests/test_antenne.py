import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
import pytest
import requests
import responses
import stamina

import radio.antenne.publication as sync_mod
from radio.antenne.publication import tenir_antenne
from radio.socle.config import AntenneConfig, Creneau, GoutConfig, GrilleConfig
from radio.socle.media import Probe, Tags, ToolError
from radio.sources.azuracast import AzuracastClient, AzuracastError, AzuracastUnavailable, Media
from tests.model_factory import NOW, add_vote, as_news, make_model_db, serve_scores

ROOT = PurePosixPath("/media/plex/Musique")
LATER = datetime(2026, 12, 1, tzinfo=UTC)


class FakeStation:
    def __init__(self, media: list[Media] | None = None, refuse: set[str] = frozenset()) -> None:
        self.media = list(media or [])
        self.refuse = refuse
        self.blobs: dict[int, bytes] = {}
        self.busy: set[str] = set()
        self.deleted: list[str] = []
        self.moved: list[tuple[str, str]] = []

    def files(self) -> list[Media]:
        return list(self.media)

    def upload(self, path: str, data: bytes) -> Media:
        if path in self.refuse:
            raise AzuracastError("HTTP 413")
        m = Media(1000 + len(self.media), f"song-{path}", path)
        self.media.append(m)
        self.blobs[m.id] = data
        return m

    def download(self, media_id: int) -> bytes:
        return self.blobs[media_id]

    def delete(self, paths: list[str]) -> list[str]:
        self.deleted += paths
        self.media = [m for m in self.media if m.path not in paths]
        return []

    def move(self, paths: list[str], directory: str) -> list[str]:
        self.moved += [(p, directory) for p in paths]
        self.media = [
            Media(m.id, m.song_id, f"{directory}/{PurePosixPath(m.path).name}")
            if m.path in paths
            else m
            for m in self.media
        ]
        return []

    def busy_song_ids(self) -> set[str]:
        return self.busy


Tagged = list[tuple[int, Tags]]


@pytest.fixture
def no_tools(monkeypatch: pytest.MonkeyPatch) -> Tagged:
    """Ni ffmpeg ni rsgain : chaque préparation est notée (titre, balises) ; toute source a une
    pochette et un ISRC."""
    tagged: Tagged = []

    def prepare(src: Path, dest: Path, codec: str, tags: Tags, rsgain: Path) -> None:
        # Une copie à la fois : la précédente est effacée une fois envoyée (des milliers au
        # remplissage du démarrage).
        assert not any(dest.parent.iterdir())
        tagged.append((int(dest.stem), tags))
        dest.write_bytes(b"mp3")

    monkeypatch.setattr(sync_mod, "probe", lambda p: Probe("flac", 200.0, 900))
    monkeypatch.setattr(sync_mod, "prepare", prepare)
    monkeypatch.setattr(sync_mod, "cover_of", lambda p: b"jpeg")
    monkeypatch.setattr(sync_mod, "read_tags", lambda p: {"tsrc": "FRZ039800212"})
    return tagged


def _settle(conn: Any) -> None:
    """Aucun fichier dans la base de démonstration : seuls les dépôts de `_pending` et la
    bibliothèque de `_library_files` en ont un."""
    conn.execute("UPDATE titres SET file = NULL")
    conn.commit()


def _pending(conn: Any, root: Path, ids: list[int]) -> dict[int, Path]:
    """Donne aux dépôts `ids` un vrai dossier : leur audio et la fiche de leur accord."""
    files = {}
    for tid in ids:
        folder = root / f"d{tid}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "titre.flac").write_bytes(b"audio")
        (folder / "fiche.json").write_text('{"licence": {"version": "1"}}')
        conn.execute(
            "UPDATE titres SET file = ? WHERE titre_id = ?", (str(folder / "titre.flac"), tid)
        )
        files[tid] = folder / "titre.flac"
    conn.commit()
    return files


def _library_files(conn: Any) -> None:
    conn.execute(
        "UPDATE titres SET file = '/media/plex/Musique/' || plex_key || '.flac' "
        "WHERE provenance = 'bibliotheque'"
    )
    conn.execute("UPDATE titres SET file = '/media/musique/x.flac' WHERE plex_key = 'p0-0'")
    conn.commit()


def _grille(
    fond: int = 0, reperes: int = 0, nouveautes: int = 0, decouvertes: int = 0
) -> GrilleConfig:
    """Grille dont le stock de chaque catégorie vaut exactement l'argument du même nom ; une
    catégorie à 0 n'attend aucun titre, et ses passages par semaine sont alors sans objet."""

    def creneau(part: float, stock: int) -> Creneau:
        return Creneau(part=part, passages=part * 14.6 * 168 / stock if stock else 1e9)

    return GrilleConfig(
        categories={
            "nouveautes": creneau(1 / 3, nouveautes),
            "decouvertes": creneau(1 / 3, decouvertes),
            "fond": creneau(1 / 6, fond),
            "reperes": creneau(1 / 6, reperes),
        }
    )


def _run(
    conn: Any,
    station: FakeStation,
    fond: int = 0,
    reperes: int = 0,
    gout: GoutConfig | None = None,
    grille: GrilleConfig | None = None,
    **cfg: Any,
) -> Any:
    return tenir_antenne(
        conn,
        station,
        AntenneConfig(**cfg),
        grille or _grille(fond, reperes),
        ROOT,
        Path("/r"),
        np.random.default_rng(0),
        LATER,
        gout=gout or GoutConfig(),
    )


def _on_air(
    conn: Any, rows: list[tuple[int, str]], since: datetime, folder: str = "antenne"
) -> FakeStation:
    """Inscrit des titres (id, catégorie) entrés à `since`, et leurs fichiers."""
    for tid, categorie in rows:
        conn.execute(
            "INSERT INTO antenne VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                tid,
                categorie,
                tid,
                f"s{tid}",
                f"{folder}/{tid}.mp3",
                since.isoformat(),
                since.isoformat(),
            ),
        )
    conn.commit()
    return FakeStation([Media(t, f"s{t}", f"{folder}/{t}.mp3") for t, _ in rows])


def _categories(conn: Any) -> dict[int, tuple[str, str]]:
    return {
        int(r[0]): (str(r[1]), str(r[2]))
        for r in conn.execute("SELECT titre_id, categorie, path FROM antenne")
    }


def test_publish_retained_depots_and_references(tmp_path: Path, no_tools: Tagged) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    _library_files(conn)
    retained = [200000 + 100 * a for a in range(8)]
    files = _pending(conn, tmp_path / "depots", retained)
    station = FakeStation([Media(1, "old", "ancien.mp3")])

    # Stock de 12 repères, rempli d'un coup : un par artiste de la bibliothèque.
    rep = _run(conn, station, reperes=12)

    assert (rep.n_published, rep.n_references, rep.errors) == (8, 12, [])
    assert rep.n_total == 20
    # L'audio d'un dépôt publié est effacé ; sa fiche, preuve de l'accord, reste.
    assert not any(f.exists() for f in files.values())
    assert all((f.parent / "fiche.json").exists() for f in files.values())
    file_of = dict(conn.execute("SELECT titre_id, file FROM titres WHERE provenance = 'depot'"))
    assert all(file_of[t] is None for t in retained)
    cats = dict(conn.execute("SELECT categorie, COUNT(*) FROM antenne GROUP BY 1").fetchall())
    assert cats == {"decouvertes": 8, "reperes": 12}
    refs = [r[0] for r in conn.execute("SELECT titre_id FROM antenne WHERE categorie = 'reperes'")]
    assert 100000 not in refs  # fichier hors de la racine Plex : jamais lu
    tags = dict(no_tools)
    assert sorted(tags) == sorted(retained + refs)
    # Un dépôt garde son artiste et son titre ; un repère prend ceux de la bibliothèque, et
    # l'ISRC et la pochette de son fichier Plex.
    assert (tags[200000].artist, tags[200000].title, tags[200000].cover) == (
        "Art 2000",
        "Titre 0",
        b"jpeg",
    )
    assert all(tags[t].isrc == "FRZ039800212" and tags[t].cover == b"jpeg" for t in refs)
    assert all(tags[t].artist.startswith("Lib ") for t in refs)
    assert all(m.path.startswith("antenne/") for m in station.media[1:])


def test_a_reference_never_gives_an_artist_a_second_title(tmp_path: Path, no_tools: Tagged) -> None:
    # Breaks if a reference is drawn for an artist who already has a title on air.
    conn = make_model_db(tmp_path)
    _settle(conn)
    _library_files(conn)
    one_each = [(100000 + 10 * a, "fond") for a in range(12)]
    station = _on_air(conn, one_each, LATER)

    rep = _run(conn, station, fond=12, reperes=12)

    # Les 12 artistes sont à l'antenne : le vivier est écarté en entier, les 12 repères manquent.
    assert (rep.n_references, rep.n_references_artist_full, rep.n_references_missing) == (0, 12, 12)
    assert no_tools == []


def test_references_fill_at_once_what_depots_leave_empty(tmp_path: Path, no_tools: Tagged) -> None:
    # Breaks if the library only fills its own share, at its usual pace (stock / sejour_semaines
    # per pass), while depots are too few: the grid then runs short and the fallback plays.
    conn = make_model_db(tmp_path)
    _settle(conn)
    _library_files(conn)
    station = _on_air(conn, [(200000, "decouvertes")], LATER)
    # Repères : 6 titres, 1 entrée par passe d'ordinaire. Découvertes : 4 titres attendus, 1 à
    # l'antenne, chacun joué 3 fois plus souvent qu'un repère : 3 x 3 = 9 repères de plus.
    grille = _grille(reperes=6, decouvertes=4)
    passes_r = grille.categories["reperes"].passages
    assert grille.categories["decouvertes"].passages == pytest.approx(3 * passes_r)

    rep = _run(conn, station, grille=grille)

    # 6 + 9 = 15 repères voulus, un par artiste : les 12 artistes de la bibliothèque, 3 manquent.
    assert (rep.n_references, rep.n_references_missing, rep.errors) == (12, 3, [])
    artists = conn.execute(
        "SELECT COUNT(DISTINCT t.artiste_id), COUNT(*) FROM antenne n "
        "JOIN titres t USING (titre_id) WHERE n.categorie = 'reperes'"
    ).fetchone()
    assert tuple(artists) == (12, 12)

    # Les dépôts arrivent : plus rien à combler, aucun repère n'entre et aucun ne sort avant la
    # fin de son séjour.
    arrivals = [(200100, "decouvertes"), (200200, "decouvertes"), (200300, "decouvertes")]
    station.media += _on_air(conn, arrivals, LATER).media
    rep = _run(conn, station, grille=grille)
    assert (rep.n_references, rep.n_references_out) == (0, 0)


def test_references_leave_a_sixth_at_a_time(tmp_path: Path, no_tools: Tagged) -> None:
    # Breaks if every reference past its stay leaves in the same pass: the library's share would
    # change all at once every sejour_semaines, and that pass would re-prepare the whole stock.
    conn = make_model_db(tmp_path)
    _settle(conn)
    _library_files(conn)
    twelve = [(100000 + 10 * a, "reperes") for a in range(12)]
    station = _on_air(conn, twelve, LATER - timedelta(weeks=7))

    rep = _run(conn, station, reperes=12)

    # Au plus 12 / 6 = 2 sorties, les plus anciennes ; leurs places reviennent à d'autres titres.
    assert (rep.n_references_out, rep.n_references) == (2, 2)
    assert conn.execute("SELECT COUNT(*) FROM antenne").fetchone()[0] == 12


def test_a_depot_enters_in_its_family(tmp_path: Path, no_tools: Tagged) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    conn.execute("UPDATE titres SET famille = 'nouveautes' WHERE titre_id = 200600")
    _pending(conn, tmp_path / "depots", [200600, 200700])
    _run(conn, FakeStation())
    assert {t: c for t, (c, _) in _categories(conn).items()} == {
        200600: "nouveautes",
        200700: "decouvertes",
    }


def test_a_retained_depot_waits_while_its_artist_is_on_air(
    tmp_path: Path, no_tools: Tagged
) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    station = _on_air(conn, [(200001, "fond")], LATER)
    files = _pending(conn, tmp_path / "depots", [200000, 200100])
    rep = _run(conn, station, fond=5)
    assert (rep.n_published, rep.n_waiting_artist) == (1, 1)
    assert files[200000].exists() and not files[200100].exists()  # il attend, son audio aussi


FLOOR = GoutConfig(plancher_nouveautes=0.5)


def _added(conn: Any, ids: list[int], weeks_ago: float) -> None:
    conn.executemany(
        "UPDATE titres SET added_at = ? WHERE titre_id = ?",
        [((LATER - timedelta(weeks=weeks_ago)).isoformat(), t) for t in ids],
    )
    conn.commit()


def test_a_non_retained_depot_under_its_floor_is_deleted_once_no_ballot_waits_for_it(
    tmp_path: Path, no_tools: Tagged
) -> None:
    # Le plancher l'a jugé : il ne passera pas. Mais tant qu'un bulletin l'attend, ou qu'il est
    # dans la dernière sélection, que /semaine fait réécouter, son audio reste.
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    files = _pending(conn, tmp_path / "depots", [300600, 300700])
    as_news(conn, 300600, 300799)  # notés 0,4375 : sous le plancher de 0,5
    _added(conn, [300600, 300700], 1)
    conn.execute("INSERT INTO tirages VALUES (1, ?, 1)", (NOW,))
    conn.execute("INSERT INTO bulletins VALUES (300600, 1, 'examen', 0, 0)")
    conn.commit()

    rep = _run(conn, FakeStation(), gout=FLOOR)

    assert (rep.n_published, rep.n_dropped) == (0, 1)
    assert files[300600].exists() and not files[300700].exists()
    assert (files[300700].parent / "fiche.json").exists()
    file_of = dict(conn.execute("SELECT titre_id, file FROM titres WHERE titre_id >= 300600"))
    assert file_of[300700] is None and file_of[300600] == str(files[300600])

    add_vote(conn, 300600, "examen", "oui")
    assert _run(conn, FakeStation(), gout=FLOOR).n_dropped == 0  # encore dans la dernière sélection
    conn.execute("INSERT INTO tirages VALUES (2, ?, 1)", (NOW,))
    conn.commit()
    rep = _run(conn, FakeStation(), gout=FLOOR)
    assert rep.n_dropped == 1 and not files[300600].exists()


def test_a_depot_held_back_by_its_artist_keeps_waiting(tmp_path: Path, no_tools: Tagged) -> None:
    # Un EP de trois titres : la règle d'un titre par artiste n'en retient qu'un. Les deux autres
    # n'ont pas été jugés : ils attendent, audio compris, d'être notés de nouveau.
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    ep = [200600, 200601, 200602]
    files = _pending(conn, tmp_path / "depots", ep)
    _added(conn, ep, 1)
    conn.execute("UPDATE notes SET retenu = 0 WHERE titre_id IN (200601, 200602)")
    conn.commit()

    rep = _run(conn, FakeStation(), gout=FLOOR)

    assert (rep.n_published, rep.n_dropped) == (1, 0)
    assert not files[200600].exists() and files[200601].exists() and files[200602].exists()


def test_a_depot_waiting_too_long_is_deleted(tmp_path: Path, no_tools: Tagged) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    files = _pending(conn, tmp_path / "depots", [300600, 300700])
    conn.execute("UPDATE notes SET retenu = 0 WHERE titre_id IN (300600, 300700)")
    conn.commit()
    _added(conn, [300600], GoutConfig().attente_max_semaines + 1)
    _added(conn, [300700], 1)

    rep = _run(conn, FakeStation())

    assert rep.n_dropped == 1
    assert not files[300600].exists() and files[300700].exists()


def test_reconcile_forgets_missing_and_counts_unknown(tmp_path: Path, no_tools: Tagged) -> None:
    conn = make_model_db(tmp_path)
    _settle(conn)
    _on_air(conn, [(5, "decouvertes")], LATER)
    station = FakeStation([Media(2, "u", "antenne/9.mp3"), Media(3, "v", "repos/8.mp3")])
    rep = _run(conn, station)
    assert (rep.n_forgotten, rep.n_unknown, rep.n_total) == (1, 2, 0)
    assert station.deleted == []  # un inconnu n'est jamais supprimé


def test_after_its_first_stay_the_best_rests_and_the_rest_leaves(
    tmp_path: Path, no_tools: Tagged
) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    best = [int(r[0]) for r in conn.execute("SELECT titre_id FROM notes ORDER BY -score")]
    ids = best[:10]
    station = _on_air(conn, [(t, "decouvertes") for t in ids], LATER - timedelta(weeks=7))
    add_vote(conn, ids[9], "examen", "oui")  # la moins bien notée, mais aimée
    station.busy = {f"s{ids[5]}"}

    rep = _run(conn, station, part_promue=0.2)

    cats = _categories(conn)
    # 9 titres jugés (le titre en cours attend) : 0,2 x 9 arrondi = 2 promus, le « oui » d'abord.
    assert rep.n_promoted == 2 and rep.n_ended == 7
    assert cats[ids[9]] == ("repos", f"repos/{ids[9]}.mp3")
    assert cats[ids[0]] == ("repos", f"repos/{ids[0]}.mp3")
    assert set(cats) == {ids[0], ids[9], ids[5]}
    assert cats[ids[5]][0] == "decouvertes"
    assert rep.n_total == 1  # le repos est hors antenne


def test_a_promotion_never_gives_an_artist_a_second_title(tmp_path: Path, no_tools: Tagged) -> None:
    # Breaks if the end of the first stay promotes a title whose artist still has another one on
    # air (here a title in play, which the dedup leaves for the next pass).
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    station = _on_air(conn, [(200001, "fond")], LATER)
    station.busy = {"s200001"}
    cohort = [200003, 200103, 200203, 200303]
    old = _on_air(conn, [(t, "decouvertes") for t in cohort], LATER - timedelta(weeks=7))
    station.media += old.media

    rep = _run(conn, station, part_promue=0.5)

    # 2 promus sur 4, par note : 200003 (0,75) donnerait un second titre à l'artiste 2000, dont
    # 200001 joue ; sa place va au suivant.
    cats = _categories(conn)
    assert (rep.n_artist_doubles, rep.n_promoted, rep.n_promotions_artist_full) == (0, 2, 1)
    assert cats[200001][0] == "fond"
    assert 200003 not in cats
    assert 200103 in cats and cats[200103][0] == "repos"


def test_an_artist_keeps_one_title_the_liked_then_in_rotation_then_best_scored(
    tmp_path: Path, no_tools: Tagged
) -> None:
    # Breaks if an artist keeps more than one title on air, or keeps the wrong one.
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    rows = [
        (200000, "fond"),
        (200001, "decouvertes"),
        (200002, "decouvertes"),
        (200100, "fond"),
        (200101, "decouvertes"),
        (200102, "decouvertes"),
        (200200, "decouvertes"),
        (200201, "fond"),
        (100000, "reperes"),
        (100001, "reperes"),
    ]
    station = _on_air(conn, rows, LATER)
    add_vote(conn, 200000, "examen", "oui")
    station.busy = {"s200201"}
    best = max(
        (200101, 200102),
        key=lambda t: conn.execute("SELECT score FROM notes WHERE titre_id = ?", (t,)).fetchone()[
            0
        ],
    )

    rep = _run(conn, station, fond=10, reperes=2)

    kept = set(_categories(conn))
    assert kept == {200000, best, 200200, 200201, 100000}  # 200201, en trop, joue : il attend
    assert rep.n_artist_doubles == 5
    assert set(station.deleted) == {
        "antenne/200001.mp3",
        "antenne/200002.mp3",
        "antenne/200100.mp3",
        f"antenne/{200101 + 200102 - best}.mp3",
        "antenne/100001.mp3",
    }
    left = [r[0] for r in conn.execute("SELECT titre_id FROM reperes_sortis")]
    assert left == [100001]  # un repère sorti n'est pas retiré avant son repos


def test_a_young_title_stays_whatever_its_score(tmp_path: Path, no_tools: Tagged) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    worst = [int(r[0]) for r in conn.execute("SELECT titre_id FROM notes ORDER BY score")]
    station = _on_air(conn, [(t, "decouvertes") for t in worst[:3]], LATER - timedelta(weeks=5))
    rep = _run(conn, station)
    assert (rep.n_promoted, rep.n_ended, rep.n_total) == (0, 0, 3)


def test_platooning_rests_the_tired_and_brings_back_the_longest_rested(
    tmp_path: Path, no_tools: Tagged
) -> None:
    conn = make_model_db(tmp_path)
    _settle(conn)
    tired = _on_air(conn, [(200000, "fond"), (200300, "fond")], LATER - timedelta(weeks=7))
    rested = _on_air(
        conn,
        [(200100, "repos"), (200400, "repos")],
        LATER - timedelta(weeks=13),
        folder="repos",
    )
    conn.execute(
        "UPDATE antenne SET since = ? WHERE titre_id = 200400",
        ((LATER - timedelta(weeks=20)).isoformat(),),
    )
    resting = _on_air(conn, [(200200, "repos")], LATER - timedelta(weeks=5), "repos")
    station = FakeStation(tired.media + rested.media + resting.media)

    rep = _run(conn, station, fond=1)

    cats = _categories(conn)
    assert (rep.n_rested, rep.n_returned) == (2, 1)
    assert cats[200400] == ("fond", "antenne/200400.mp3")  # au repos depuis le plus longtemps
    assert cats[200100][0] == cats[200200][0] == "repos"
    assert cats[200000] == ("repos", "repos/200000.mp3")
    assert rep.n_total == 1


def test_a_recurrent_expires_eighteen_months_after_its_first_play(
    tmp_path: Path, no_tools: Tagged
) -> None:
    conn = make_model_db(tmp_path)
    _settle(conn)
    station = _on_air(conn, [(200000, "fond")], LATER - timedelta(weeks=2))
    conn.execute(
        "UPDATE antenne SET published_at = ?", ((LATER - timedelta(weeks=79)).isoformat(),)
    )
    conn.commit()
    rep = _run(conn, station, fond=5)
    assert rep.n_expired == 1 and station.deleted == ["antenne/200000.mp3"]


def test_references_rotate_and_rest_before_coming_back(tmp_path: Path, no_tools: Tagged) -> None:
    conn = make_model_db(tmp_path)
    _settle(conn)
    _library_files(conn)
    conn.execute(
        "UPDATE titres SET file = NULL WHERE provenance = 'bibliotheque' "
        "AND plex_key NOT IN ('p1-0', 'p1-1')"
    )
    station = _on_air(conn, [(100010, "reperes")], LATER - timedelta(weeks=7))

    rep = _run(conn, station, reperes=6)

    # Le repère fatigué sort ; seul l'autre titre lisible peut entrer, l'ancien se repose.
    assert rep.n_references_out == 1 and station.deleted == ["antenne/100010.mp3"]
    assert [t for t, _ in no_tools] == [100011]
    left = conn.execute("SELECT titre_id FROM reperes_sortis").fetchall()
    assert [r[0] for r in left] == [100010]


def test_a_reference_is_read_only_under_the_plex_root(tmp_path: Path, no_tools: Tagged) -> None:
    # Breaks if a library path outside the Plex root, relative, or climbing out with `..` is read.
    conn = make_model_db(tmp_path)
    _settle(conn)
    conn.execute("UPDATE titres SET file = NULL WHERE provenance = 'bibliotheque'")
    files = {
        "p1-0": "/media/plex/Musique/p1-0.flac",
        "p2-0": "/media/musique/p2-0.flac",
        "p3-0": "media/plex/Musique/p3-0.flac",
        "p4-0": "/media/plex/Musique/../../../etc/p4-0.flac",
    }
    conn.executemany(
        "UPDATE titres SET file = ? WHERE plex_key = ?", [(f, k) for k, f in files.items()]
    )
    conn.commit()

    # Room for 8 references, one artist each: only the path guard can leave three out.
    rep = _run(conn, FakeStation(), reperes=48)

    assert [t for t, _ in no_tools] == [100010]
    assert rep.n_references == 1


def test_upload_refusal_is_reported_and_file_kept(tmp_path: Path, no_tools: Tagged) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    files = _pending(conn, tmp_path / "depots", [200000])
    rep = _run(conn, FakeStation(refuse={"antenne/200000.mp3"}))
    assert rep.errors == ["envoi 200000 : HTTP 413"]
    assert files[200000].exists()
    assert conn.execute("SELECT file FROM titres WHERE titre_id = 200000").fetchone()[0] is not None


def test_a_depot_removed_from_antenna_is_never_republished(
    tmp_path: Path, no_tools: Tagged
) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    _pending(conn, tmp_path / "depots", [200000])
    station = FakeStation()
    assert _run(conn, station).n_published == 1
    assert conn.execute("SELECT file FROM titres WHERE titre_id = 200000").fetchone()[0] is None

    station.media = []  # retiré dans l'interface d'AzuraCast, ou sorti en fin de séjour
    rep = _run(conn, station)
    assert (rep.n_forgotten, rep.n_published, rep.errors) == (1, 0, [])
    assert station.media == []


def test_voted_no_leaves_the_antenna_unless_busy(tmp_path: Path, no_tools: Tagged) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    _library_files(conn)
    rows = [(200000, "decouvertes"), (200001, "decouvertes")]
    rows += [(200002, "decouvertes"), (100010, "reperes")]
    station = _on_air(conn, rows, LATER)
    for tid in (200000, 200001, 100010):
        add_vote(conn, tid, "examen", "non")
    station.busy = {"s200001"}
    # Seuls deux titres de la bibliothèque sont lisibles, dont le repère voté « non ».
    conn.execute(
        "UPDATE titres SET file = NULL WHERE provenance = 'bibliotheque' "
        "AND plex_key NOT IN ('p1-0', 'p1-1')"
    )
    conn.commit()

    rep = _run(conn, station, reperes=1)

    assert sorted(station.deleted) == ["antenne/100010.mp3", "antenne/200000.mp3"]
    assert rep.n_voted_out == 2
    on_air = {r[0] for r in conn.execute("SELECT titre_id FROM antenne")}
    assert {200001, 200002} <= on_air and not on_air & {200000, 100010}
    assert [t for t, _ in no_tools] == [100011]  # le repère voté « non » n'est pas repris

    station.busy = set()
    assert _run(conn, station).n_voted_out == 1  # le titre en cours sort à la passe suivante


def test_a_waiting_depot_voted_no_is_never_published(tmp_path: Path, no_tools: Tagged) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    files = _pending(conn, tmp_path / "depots", [200000])
    add_vote(conn, 200000, "lecon", "non")
    station = FakeStation()
    rep = _run(conn, station)
    assert (rep.n_voted_out, rep.n_published, rep.errors) == (1, 0, [])
    assert station.media == [] and not files[200000].exists()
    assert conn.execute("SELECT file FROM titres WHERE titre_id = 200000").fetchone()[0] is None


def test_a_failed_reference_is_skipped_without_failing_the_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    _settle(conn)
    _library_files(conn)

    def prepare(src: Path, dest: Path, codec: str, tags: Tags, rsgain: Path) -> None:
        if int(dest.stem) % 2:
            raise ToolError("ffmpeg : code 1")
        dest.write_bytes(b"mp3")

    monkeypatch.setattr(sync_mod, "probe", lambda p: Probe("flac", 200.0, None))
    monkeypatch.setattr(sync_mod, "prepare", prepare)
    monkeypatch.setattr(sync_mod, "cover_of", lambda p: None)
    monkeypatch.setattr(sync_mod, "read_tags", lambda p: {})
    rep = _run(conn, FakeStation(), reperes=48)

    assert rep.errors == []
    # Besoin de 48, un titre sur deux échoue : un titre qui échoue ne prend pas la place de son
    # artiste, les 12 artistes entrent ; le reste manque.
    assert (rep.n_references, rep.n_references_missing) == (12, 36)
    assert rep.skipped_references
    assert all(s.endswith("ffmpeg : code 1") for s in rep.skipped_references)


def test_a_reference_without_cover_is_counted(
    tmp_path: Path, no_tools: Tagged, monkeypatch: pytest.MonkeyPatch
) -> None:
    conn = make_model_db(tmp_path)
    _settle(conn)
    _library_files(conn)
    monkeypatch.setattr(sync_mod, "cover_of", lambda p: None)
    rep = _run(conn, FakeStation(), reperes=24)
    assert rep.errors == [] and rep.n_references > 0
    assert rep.n_references == rep.n_references_no_cover
    assert all(t.cover is None for _, t in no_tools)


API = "http://127.0.0.1:8080/api/station/1"
NOWPLAYING = "http://127.0.0.1:8080/api/nowplaying/1"


@responses.activate
def test_client_shapes() -> None:
    responses.get(API + "/files", json=[{"id": 3, "song_id": "s", "path": "antenne/1.mp3"}])
    responses.post(API + "/files", json={"id": 4, "song_id": "t", "path": "antenne/2.mp3"})
    responses.put(API + "/files/batch", json={"success": True, "errors": ["antenne/1.mp3: x"]})
    responses.get(API + "/queue", json=[{"song": {"id": "s"}}, {"song": {"id": "u"}}])
    responses.get(NOWPLAYING, json={"is_online": True, "now_playing": {"song": {"id": "v"}}})
    c = AzuracastClient("http://127.0.0.1:8080/", "cle")
    assert c.files() == [Media(3, "s", "antenne/1.mp3")]
    assert c.upload("antenne/2.mp3", b"ab") == Media(4, "t", "antenne/2.mp3")
    body = json.loads(responses.calls[1].request.body)
    assert body == {"path": "antenne/2.mp3", "file": "YWI="}
    assert c.delete(["antenne/1.mp3"]) == ["antenne/1.mp3: x"]
    assert json.loads(responses.calls[2].request.body) == {
        "do": "delete",
        "files": ["antenne/1.mp3"],
    }
    assert c.busy_song_ids() == {"s", "u", "v"}
    assert c.move(["antenne/1.mp3"], "repos") == ["antenne/1.mp3: x"]
    assert json.loads(responses.calls[-1].request.body) == {
        "do": "move",
        "files": ["antenne/1.mp3"],
        "currentDirectory": "",
        "directory": "repos",
    }
    assert all(call.request.headers["X-API-Key"] == "cle" for call in responses.calls)


@responses.activate
def test_offline_station_has_no_current_song() -> None:
    responses.get(API + "/queue", json=[])
    responses.get(NOWPLAYING, json={"is_online": False, "now_playing": None})
    assert AzuracastClient("http://127.0.0.1:8080", "k").busy_song_ids() == set()


@responses.activate
def test_client_refusal_is_an_error() -> None:
    responses.post(API + "/files", status=413)
    with pytest.raises(AzuracastError):
        AzuracastClient("http://127.0.0.1:8080", "k").upload("antenne/1.mp3", b"")


@responses.activate
def test_a_throttled_station_is_retried_then_unavailable() -> None:
    # 429 : AzuraCast limite le débit, comme une panne passagère (RFC 6585 §4).
    responses.get(API + "/files", status=429)
    with pytest.raises(AzuracastUnavailable):
        AzuracastClient("http://127.0.0.1:8080", "k").files()
    assert len(responses.calls) == 3


@responses.activate
def test_a_non_json_answer_is_unavailable_not_a_crash() -> None:
    responses.get(API + "/files", body="<html>maintenance</html>")
    with pytest.raises(AzuracastUnavailable):
        AzuracastClient("http://127.0.0.1:8080", "k").files()


@responses.activate
def test_a_non_json_answer_to_a_write_is_not_sent_again() -> None:
    # La station a pu exécuter l'écriture avant de répondre une page : la renvoyer créerait une
    # seconde playlist ou importerait deux fois la même liste.
    responses.post(API + "/files", body="<html>maintenance</html>")
    with pytest.raises(AzuracastUnavailable):
        AzuracastClient("http://127.0.0.1:8080", "k").upload("antenne/1.mp3", b"")
    assert len(responses.calls) == 1


@responses.activate
def test_a_write_that_fails_is_not_sent_again() -> None:
    # Une panne n'est pas un refus : la station a pu écrire avant de tomber. Renvoyer l'envoi
    # téléverserait le fichier deux fois.
    responses.post(API + "/files", status=503)
    with pytest.raises(AzuracastUnavailable):
        AzuracastClient("http://127.0.0.1:8080", "k").upload("antenne/1.mp3", b"")
    assert len(responses.calls) == 1


@responses.activate
def test_a_read_timing_out_is_tried_five_times_however_long(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Chaque tentative expire à 120 s ; une horloge simulée les compte sans les attendre. Les 45 s
    # au total par défaut de stamina n'en laisseraient passer qu'une.
    clock = [1_000.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    stamina.set_testing(False)

    def timeout(_: Any) -> Any:
        clock[0] += 120
        raise requests.Timeout

    responses.add_callback(responses.GET, API + "/files", callback=timeout)
    with pytest.raises(AzuracastUnavailable):
        AzuracastClient("http://127.0.0.1:8080", "k").files()
    assert len(responses.calls) == 5
