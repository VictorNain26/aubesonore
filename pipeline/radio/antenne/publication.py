"""Bibliothèque d'antenne (docs/conception.md §6) : ce que le pipeline publie dans `antenne/`, et le
cycle de vie de chaque titre (docs/recherches/2026-10-02-cycle-de-vie.md §4).

AzuraCast fait autorité : un titre de la base absent d'AzuraCast est oublié et compté ; un
fichier d'`antenne/` ou de `repos/` inconnu du pipeline est compté, jamais supprimé. Un dépôt
n'est publié qu'une fois : sorti de l'antenne, il n'y revient pas. Un titre voté « non » en sort.

Un titre sort par âge, jamais par score : le score choisit seulement qui est promu au fond. Le
titre en cours et la file de l'AutoDJ ne bougent jamais : ils attendent la passe suivante.

Un artiste n'a qu'un titre à l'antenne, repos compris puisqu'un titre au repos revient au fond
(décision du 2026-10-11 : la variété d'abord).
"""

import math
import sqlite3
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

import numpy as np

from radio.bibliotheque.poids import poids_ecoute
from radio.socle.config import AntenneConfig, GoutConfig, GrilleConfig
from radio.socle.media import Tags, ToolError, cover_of, isrc_of, prepare, probe, read_tags
from radio.sources.azuracast import AzuracastError, Media

FOLDER = "antenne"
REST = "repos"


class MediaStore(Protocol):
    def files(self) -> list[Media]: ...

    def upload(self, path: str, data: bytes) -> Media: ...

    def delete(self, paths: list[str]) -> list[str]: ...

    def move(self, paths: list[str], directory: str) -> list[str]: ...

    def busy_song_ids(self) -> set[str]: ...


@dataclass
class RapportAntenne:
    n_forgotten: int = 0
    n_unknown: int = 0
    n_voted_out: int = 0
    n_published: int = 0
    n_waiting_artist: int = 0
    n_dropped: int = 0
    n_references: int = 0
    n_references_no_cover: int = 0
    n_artist_doubles: int = 0
    n_promoted: int = 0
    n_promotions_artist_full: int = 0
    n_ended: int = 0
    n_rested: int = 0
    n_returned: int = 0
    n_expired: int = 0
    n_references_out: int = 0
    # Artistes du vivier des repères écartés parce qu'ils ont déjà un titre à l'antenne.
    n_references_artist_full: int = 0
    # Repères qui manquent au besoin en fin de tirage : vivier épuisé (un titre par artiste,
    # repos), ou titres en échec (`skipped_references`, `errors`).
    n_references_missing: int = 0
    n_total: int = 0
    skipped_references: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _insert(conn: sqlite3.Connection, tid: int, categorie: str, m: Media, now: str) -> None:
    with conn:
        conn.execute(
            "INSERT INTO antenne VALUES (?, ?, ?, ?, ?, ?, ?)",
            (tid, categorie, m.id, m.song_id, m.path, now, now),
        )
        # Un dépôt publié n'a plus de fichier à lui : AzuraCast garde la copie d'antenne.
        conn.execute(
            "UPDATE titres SET file = NULL WHERE titre_id = ? AND provenance = 'depot'", (tid,)
        )


def realigner(conn: sqlite3.Connection, media: list[Media], rep: RapportAntenne) -> None:
    ours = {m.path for m in media if m.path.startswith((f"{FOLDER}/", f"{REST}/"))}
    known = {str(r[0]) for r in conn.execute("SELECT path FROM antenne")}
    gone = known - ours
    with conn:
        conn.executemany("DELETE FROM antenne WHERE path = ?", [(p,) for p in gone])
    rep.n_forgotten = len(gone)
    rep.n_unknown = len(ours - known)


def _upload(
    conn: sqlite3.Connection,
    station: MediaStore,
    tid: int,
    categorie: str,
    file: Path,
    now: str,
    rep: RapportAntenne,
) -> bool:
    """Envoie une copie préparée, puis l'efface, envoyée ou non : une seule à la fois sur le
    disque, quand une passe en prépare des milliers (le remplissage du démarrage)."""
    try:
        m = station.upload(f"{FOLDER}/{tid}.mp3", file.read_bytes())
    except AzuracastError as e:
        rep.errors.append(f"envoi {tid} : {e}")
        return False
    finally:
        file.unlink(missing_ok=True)
    _insert(conn, tid, categorie, m, now)
    return True


def _forget_file(conn: sqlite3.Connection, tid: int, file: str) -> None:
    """Efface l'audio d'un dépôt ; sa fiche reste dans son dossier, preuve de l'accord donné."""
    Path(file).unlink(missing_ok=True)
    with conn:
        conn.execute("UPDATE titres SET file = NULL WHERE titre_id = ?", (tid,))


def _remove(
    conn: sqlite3.Connection, station: MediaStore, paths: list[str], rep: RapportAntenne
) -> int:
    """Supprime de l'antenne ; renvoie le nombre de retraits réussis."""
    if not paths:
        return 0
    errors = station.delete(paths)
    rep.errors += [f"retrait : {e}" for e in errors]
    done = [p for p in paths if not any(e.startswith(f"{p}:") for e in errors)]
    with conn:
        conn.executemany("DELETE FROM antenne WHERE path = ?", [(p,) for p in done])
    return len(done)


def retirer_refuses(conn: sqlite3.Connection, station: MediaStore, rep: RapportAntenne) -> None:
    """Un titre voté « non » sort de l'antenne (repères compris), sauf s'il est en cours ou en
    file : il sortira à la passe suivante. Un dépôt en attente voté « non » n'est jamais publié :
    son audio est effacé."""
    rows = conn.execute(
        """
        SELECT n.path, n.song_id FROM antenne n JOIN votes v USING (titre_id)
        WHERE v.vote = 'non' ORDER BY n.titre_id
        """
    ).fetchall()
    if rows:
        busy = station.busy_song_ids()
        rep.n_voted_out += _remove(conn, station, [str(p) for p, s in rows if s not in busy], rep)
    waiting = conn.execute(
        """
        SELECT t.titre_id, t.file FROM titres t JOIN votes v USING (titre_id)
        WHERE t.provenance = 'depot' AND t.file IS NOT NULL AND v.vote = 'non'
        """
    ).fetchall()
    for tid, file in waiting:
        _forget_file(conn, int(tid), str(file))
        rep.n_voted_out += 1


def _depot_tags(conn: sqlite3.Connection, tid: int, src: Path) -> Tags:
    artist, title, album, isrc = conn.execute(
        "SELECT a.name, t.title, t.album, t.isrc FROM titres t JOIN artistes a USING (artiste_id) "
        "WHERE t.titre_id = ?",
        (tid,),
    ).fetchone()
    return Tags(str(artist), str(title), str(album), cover_of(src), isrc)


def publier_retenus(
    conn: sqlite3.Connection, station: MediaStore, rsgain: Path, now: str, rep: RapportAntenne
) -> None:
    """Publie les dépôts retenus par le modèle et jamais votés « non », un par artiste libre : un
    artiste qui a déjà un titre à l'antenne attend que le précédent soit sorti (BBC 6 Music,
    docs/recherches/2026-10-02-programmation.md §2). La copie d'antenne est préparée à part ;
    l'audio du dépôt est effacé une fois envoyé."""
    rows = conn.execute(
        """
        SELECT t.titre_id, t.file, t.famille, t.artiste_id FROM titres t
        JOIN notes s USING (titre_id)
        LEFT JOIN antenne n USING (titre_id)
        WHERE t.provenance = 'depot' AND t.file IS NOT NULL AND s.retenu = 1
          AND n.titre_id IS NULL
          AND t.titre_id NOT IN (SELECT titre_id FROM votes WHERE vote = 'non')
        ORDER BY s.score DESC, t.titre_id
        """
    ).fetchall()
    taken = {
        int(r[0])
        for r in conn.execute("SELECT t.artiste_id FROM antenne n JOIN titres t USING (titre_id)")
    }
    with tempfile.TemporaryDirectory() as tmp:
        for tid, file, famille, artist in rows:
            if int(artist) in taken:
                rep.n_waiting_artist += 1
                continue
            src = Path(str(file))
            if not src.exists():
                rep.errors.append(f"dépôt introuvable : {tid}")
                continue
            dest = Path(tmp) / f"{tid}.mp3"
            try:
                prepare(src, dest, probe(src).codec, _depot_tags(conn, int(tid), src), rsgain)
            except ToolError as e:
                dest.unlink(missing_ok=True)
                rep.errors.append(f"dépôt {tid} : {e}")
                continue
            if _upload(conn, station, int(tid), str(famille), dest, now, rep):
                taken.add(int(artist))
                src.unlink(missing_ok=True)
                rep.n_published += 1


def effacer_non_retenus(
    conn: sqlite3.Connection, gout: GoutConfig, now: datetime, rep: RapportAntenne
) -> None:
    """Efface l'audio d'un dépôt non retenu qui a été jugé : noté sous le plancher de sa famille,
    ou en attente depuis plus de `attente_max_semaines`. Un dépôt retenu nulle part pour une
    autre raison (le quota de sa famille, un autre titre de son artiste) attend : il sera noté de
    nouveau à la passe suivante. Jamais tant qu'un bulletin l'attend, ni tant qu'il est dans la
    dernière sélection, que /semaine fait réécouter jusqu'au tirage suivant."""
    floors = gout.planchers
    rows = conn.execute(
        """
        SELECT t.titre_id, t.file, t.famille, s.score, t.added_at
        FROM titres t JOIN notes s USING (titre_id)
        WHERE t.provenance = 'depot' AND t.file IS NOT NULL AND s.retenu = 0
          AND t.titre_id NOT IN (
              SELECT b.titre_id FROM bulletins b LEFT JOIN votes v USING (titre_id)
              WHERE v.titre_id IS NULL
          )
          AND t.titre_id NOT IN (
              SELECT titre_id FROM bulletins
              WHERE tirage_id = (SELECT MAX(tirage_id) FROM tirages)
          )
        """
    ).fetchall()
    too_old = _weeks_ago(now, gout.attente_max_semaines)
    for tid, file, famille, score, added_at in rows:
        if float(score) < floors[str(famille)] or str(added_at) <= too_old:
            _forget_file(conn, int(tid), str(file))
            rep.n_dropped += 1


def _under(root: PurePosixPath, file: str) -> bool:
    p = PurePosixPath(file)
    return p.is_absolute() and ".." not in p.parts and p.is_relative_to(root)


def _move(
    conn: sqlite3.Connection,
    station: MediaStore,
    paths: list[str],
    directory: str,
    categorie: str,
    now: str,
    rep: RapportAntenne,
) -> int:
    """Déplace dans `directory` et change de catégorie ; renvoie le nombre de déplacements
    réussis."""
    if not paths:
        return 0
    errors = station.move(paths, directory)
    rep.errors += [f"déplacement : {e}" for e in errors]
    done = [p for p in paths if not any(e.startswith(f"{p}:") for e in errors)]
    with conn:
        conn.executemany(
            "UPDATE antenne SET path = ?, categorie = ?, since = ? WHERE path = ?",
            [(f"{directory}/{PurePosixPath(p).name}", categorie, now, p) for p in done],
        )
    return len(done)


def un_par_artiste(
    conn: sqlite3.Connection,
    station: MediaStore,
    busy: set[str],
    now: datetime,
    rep: RapportAntenne,
) -> None:
    """Un artiste à plusieurs titres n'en garde qu'un : un « oui » d'abord, puis un titre en
    rotation, puis la note du modèle, puis le plus récent. Les autres sortent ; un repère sorti
    n'est pas tiré de nouveau avant `repos_semaines`. Un titre en cours ou en file attend la passe
    suivante."""
    rows = conn.execute(
        """
        SELECT n.titre_id, n.path, n.song_id, n.categorie, t.artiste_id FROM antenne n
        JOIN titres t USING (titre_id)
        LEFT JOIN notes s USING (titre_id)
        LEFT JOIN votes v ON v.titre_id = n.titre_id AND v.vote = 'oui'
        ORDER BY t.artiste_id, v.titre_id IS NULL,
                 n.categorie NOT IN ('nouveautes', 'decouvertes'), COALESCE(s.score, 0) DESC,
                 n.published_at DESC, n.titre_id
        """
    ).fetchall()
    kept: set[int] = set()
    out: list[tuple[int, str, str]] = []
    for tid, path, song, categorie, artist in rows:
        if artist not in kept:
            kept.add(int(artist))
        elif song not in busy:
            out.append((int(tid), str(path), str(categorie)))
    rep.n_artist_doubles = _remove(conn, station, [p for _, p, _ in out], rep)
    still = {int(r[0]) for r in conn.execute("SELECT titre_id FROM antenne")}
    with conn:
        conn.executemany(
            "INSERT INTO reperes_sortis VALUES (?, ?) "
            "ON CONFLICT (titre_id) DO UPDATE SET left_at = excluded.left_at",
            [(t, now.isoformat()) for t, _, c in out if c == "reperes" and t not in still],
        )


def _weeks_ago(now: datetime, weeks: int) -> str:
    return (now - timedelta(weeks=weeks)).isoformat()


def finir_sejours(
    conn: sqlite3.Connection,
    station: MediaStore,
    cfg: AntenneConfig,
    busy: set[str],
    now: datetime,
    rep: RapportAntenne,
) -> None:
    """Après `sejour_semaines` semaines, la part `part_promue` la meilleure d'une cohorte (un
    « oui » d'abord, puis la note du modèle) part au repos avant le fond ; le reste sort. Un
    titre dont l'artiste a un autre titre à l'antenne n'est pas promu : il est compté et sa place
    va au suivant de la cohorte."""
    rows = conn.execute(
        """
        SELECT n.path, n.song_id, t.artiste_id FROM antenne n
        JOIN titres t USING (titre_id)
        LEFT JOIN notes s USING (titre_id)
        LEFT JOIN votes v ON v.titre_id = n.titre_id AND v.vote = 'oui'
        WHERE n.categorie IN ('nouveautes', 'decouvertes') AND n.since <= ?
        ORDER BY v.titre_id IS NULL, COALESCE(s.score, 0) DESC, n.titre_id
        """,
        (_weeks_ago(now, cfg.sejour_semaines),),
    ).fetchall()
    due = [(str(p), int(a)) for p, song, a in rows if song not in busy]
    leaving = {p for p, _ in due}
    taken = {
        int(a)
        for p, a in conn.execute(
            "SELECT n.path, t.artiste_id FROM antenne n JOIN titres t USING (titre_id)"
        )
        if p not in leaving
    }
    k = round(cfg.part_promue * len(due))
    promoted: list[str] = []
    for path, artist in due:
        if len(promoted) == k:
            break
        if artist in taken:
            rep.n_promotions_artist_full += 1
            continue
        taken.add(artist)
        promoted.append(path)
    rep.n_promoted = _move(conn, station, promoted, REST, "repos", now.isoformat(), rep)
    rep.n_ended = _remove(conn, station, [p for p, _ in due if p not in set(promoted)], rep)


def perimer(
    conn: sqlite3.Connection,
    station: MediaStore,
    cfg: AntenneConfig,
    busy: set[str],
    now: datetime,
    rep: RapportAntenne,
) -> None:
    """Un recurrent sort pour de bon `vie_semaines` semaines après sa première diffusion."""
    rows = conn.execute(
        "SELECT path, song_id FROM antenne WHERE categorie IN ('fond', 'repos') "
        "AND published_at <= ? ORDER BY titre_id",
        (_weeks_ago(now, cfg.vie_semaines),),
    ).fetchall()
    rep.n_expired = _remove(conn, station, [str(p) for p, s in rows if s not in busy], rep)


def platoon(
    conn: sqlite3.Connection,
    station: MediaStore,
    cfg: AntenneConfig,
    stock: int,
    busy: set[str],
    now: datetime,
    rep: RapportAntenne,
) -> None:
    """Auto-platooning (MusicMaster) : un recurrent présent au fond depuis `sejour_semaines`
    semaines part au repos ; les places libres reviennent à ceux qui se reposent depuis le plus
    longtemps, au moins `repos_semaines` semaines."""
    stamp = now.isoformat()
    tired = conn.execute(
        "SELECT path, song_id FROM antenne WHERE categorie = 'fond' AND since <= ? "
        "ORDER BY since, titre_id",
        (_weeks_ago(now, cfg.sejour_semaines),),
    ).fetchall()
    rep.n_rested = _move(
        conn, station, [str(p) for p, s in tired if s not in busy], REST, "repos", stamp, rep
    )
    on_air = conn.execute("SELECT COUNT(*) FROM antenne WHERE categorie = 'fond'").fetchone()[0]
    rested = conn.execute(
        "SELECT path FROM antenne WHERE categorie = 'repos' AND since <= ? "
        "ORDER BY since, titre_id LIMIT ?",
        (_weeks_ago(now, cfg.repos_semaines), max(0, stock - on_air)),
    ).fetchall()
    rep.n_returned = _move(conn, station, [str(r[0]) for r in rested], FOLDER, "fond", stamp, rep)


def _retire_references(
    conn: sqlite3.Connection,
    station: MediaStore,
    cfg: AntenneConfig,
    busy: set[str],
    now: datetime,
    rep: RapportAntenne,
) -> None:
    """Les repères restés `sejour_semaines` semaines sortent, les plus anciens d'abord, au plus un
    sur `sejour_semaines` par passe : entrés ensemble (le remplissage du démarrage), ils sortent
    étalés, et la part de la bibliothèque se renouvelle chaque semaine plutôt que d'un bloc.
    Ceux en cours ou en file d'attente restent ; leur sortie est datée pour le repos."""
    total = conn.execute("SELECT COUNT(*) FROM antenne WHERE categorie = 'reperes'").fetchone()[0]
    tired = conn.execute(
        "SELECT titre_id, path, song_id FROM antenne WHERE categorie = 'reperes' "
        "AND since <= ? ORDER BY since, titre_id",
        (_weeks_ago(now, cfg.sejour_semaines),),
    ).fetchall()
    out = [(int(t), str(p)) for t, p, s in tired if s not in busy]
    out = out[: math.ceil(total / cfg.sejour_semaines)]
    removed = _remove(conn, station, [p for _, p in out], rep)
    still = {int(r[0]) for r in conn.execute("SELECT titre_id FROM antenne")}
    stamp = now.isoformat()
    with conn:
        conn.executemany(
            "INSERT INTO reperes_sortis VALUES (?, ?) "
            "ON CONFLICT (titre_id) DO UPDATE SET left_at = excluded.left_at",
            [(t, stamp) for t, _ in out if t not in still],
        )
    rep.n_references_out = removed


def _reference_pool(
    conn: sqlite3.Connection, cfg: AntenneConfig, now: datetime, root: PurePosixPath
) -> list[Any]:
    """Les titres de la bibliothèque qui peuvent devenir repères : lisibles sous `root`, pas à
    l'antenne, reposés depuis `repos_semaines` semaines, jamais votés « non »."""
    return [
        r
        for r in conn.execute(
            """
            SELECT t.titre_id, a.name, t.title, t.file, t.plays, t.artiste_id, t.album
            FROM titres t JOIN artistes a USING (artiste_id)
            LEFT JOIN antenne n USING (titre_id)
            LEFT JOIN reperes_sortis o USING (titre_id)
            WHERE t.provenance = 'bibliotheque' AND t.file IS NOT NULL AND n.titre_id IS NULL
              AND (o.left_at IS NULL OR o.left_at <= ?)
              AND t.titre_id NOT IN (SELECT titre_id FROM votes WHERE vote = 'non')
            ORDER BY t.titre_id
            """,
            (_weeks_ago(now, cfg.repos_semaines),),
        )
        if _under(root, str(r[3]))
    ]


def a_combler(conn: sqlite3.Connection, grille: GrilleConfig) -> int:
    """Repères qu'il faut en plus pour tenir la part des catégories que les dépôts ne remplissent
    pas encore : chaque titre manquant, compté en passages par semaine, devient autant de repères
    joués à leur propre rythme."""
    on_air: dict[str, int] = dict(
        conn.execute("SELECT categorie, COUNT(*) FROM antenne GROUP BY categorie")
    )
    per_week = grille.categories["reperes"].passages
    return math.ceil(
        sum(
            max(0, grille.stock(c) - on_air.get(c, 0)) * grille.categories[c].passages / per_week
            for c in ("nouveautes", "decouvertes", "fond")
        )
    )


def tourner_reperes(
    conn: sqlite3.Connection,
    station: MediaStore,
    cfg: AntenneConfig,
    grille: GrilleConfig,
    root: PurePosixPath,
    rsgain: Path,
    rng: np.random.Generator,
    busy: set[str],
    now: datetime,
    rep: RapportAntenne,
) -> None:
    """Les repères tournent aussi : chacun reste au moins `sejour_semaines` semaines, puis cède sa
    place à un autre (`_retire_references`), tiré selon l'écoute parmi ceux qui ne sont pas passés
    depuis `repos_semaines` semaines. Le stock se complète à chaque passe : les entrées suivent les
    sorties, étalées. Tant que les dépôts manquent, la bibliothèque porte l'antenne : les repères
    prennent d'un coup la part que les autres catégories n'ont pas (`a_combler`) ; les repères en
    trop sortent avec les autres, à mesure que les dépôts arrivent. Un titre dont l'artiste a déjà
    un titre à l'antenne est écarté ; le tirage continue jusqu'au besoin, et ce qui manque à la fin
    (vivier épuisé, échecs) est compté. Le fichier Plex n'est que lu : ses balises (album, ISRC) et
    sa pochette passent dans la copie préparée, déposée puis effacée."""
    _retire_references(conn, station, cfg, busy, now, rep)
    on_air = conn.execute("SELECT COUNT(*) FROM antenne WHERE categorie = 'reperes'").fetchone()[0]
    need = grille.stock("reperes") + a_combler(conn, grille) - on_air
    if need <= 0:
        return
    pool = _reference_pool(conn, cfg, now, root)
    taken = {
        int(r[0])
        for r in conn.execute("SELECT t.artiste_id FROM antenne n JOIN titres t USING (titre_id)")
    }
    rep.n_references_artist_full = len({int(r[5]) for r in pool} & taken)
    # Tirage pondéré sans remise de tout le vivier, dans l'ordre : clés exponentielles divisées
    # par le poids (Efraimidis et Spirakis, « Weighted random sampling with a reservoir », 2006).
    w = np.array([poids_ecoute(int(r[4])) for r in pool])
    order = np.argsort(rng.exponential(size=len(pool)) / w, kind="stable")
    added = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i in order:
            if added >= need:
                break
            tid, artist, title, file = int(pool[i][0]), str(pool[i][1]), str(pool[i][2]), pool[i][3]
            artist_id, album = int(pool[i][5]), str(pool[i][6])
            if artist_id in taken:
                continue
            dest = Path(tmp) / f"{tid}.mp3"
            src = Path(str(file))
            try:
                p = probe(src)
                tags = Tags(artist, title, album, cover_of(src), isrc_of(read_tags(src)))
                prepare(src, dest, p.codec, tags, rsgain)
            except ToolError as e:
                dest.unlink(missing_ok=True)
                rep.skipped_references.append(f"repère {tid} : {e}")
                continue
            if not _upload(conn, station, tid, "reperes", dest, now.isoformat(), rep):
                continue
            taken.add(artist_id)
            added += 1
            rep.n_references += 1
            if tags.cover is None:
                rep.n_references_no_cover += 1
    rep.n_references_missing = need - added


def tenir_antenne(
    conn: sqlite3.Connection,
    station: MediaStore,
    cfg: AntenneConfig,
    grille: GrilleConfig,
    root: PurePosixPath,
    rsgain: Path,
    rng: np.random.Generator,
    now: datetime,
    *,
    gout: GoutConfig,
) -> RapportAntenne:
    rep = RapportAntenne()
    stamp = now.isoformat()
    realigner(conn, station.files(), rep)
    retirer_refuses(conn, station, rep)
    publier_retenus(conn, station, rsgain, stamp, rep)
    effacer_non_retenus(conn, gout, now, rep)
    busy = station.busy_song_ids()
    un_par_artiste(conn, station, busy, now, rep)
    finir_sejours(conn, station, cfg, busy, now, rep)
    perimer(conn, station, cfg, busy, now, rep)
    platoon(conn, station, cfg, grille.stock("fond"), busy, now, rep)
    tourner_reperes(conn, station, cfg, grille, root, rsgain, rng, busy, now, rep)
    rep.n_total = conn.execute(
        "SELECT COUNT(*) FROM antenne WHERE categorie != 'repos'"
    ).fetchone()[0]
    return rep
