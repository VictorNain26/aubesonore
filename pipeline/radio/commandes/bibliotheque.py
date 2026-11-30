"""La bibliothèque Plex, section « Musique » : la vérité du goût et la source des repères."""

from pathlib import PurePosixPath

import requests
from plexapi.exceptions import PlexApiException

from radio.bibliotheque.synchro import BibliothequeVideError, synchroniser_bibliotheque
from radio.commandes import commun
from radio.commandes.commun import _db, _echo, _fail, _n, _now, _record, _stage, app
from radio.sources.plex import PlexSource, SectionInterditeError


@app.command("bibliotheque")
@_stage("bibliotheque")
def bibliotheque() -> None:
    """Lit la bibliothèque Plex et l'inscrit : un titre par piste, avec son artiste."""
    settings = commun._settings()
    if settings.plex_token is None or not settings.plex_music_section:
        _fail("PLEX_TOKEN et PLEX_MUSIC_SECTION doivent être définis dans .env", 2)
    try:
        tracks = PlexSource(
            settings.plex_url,
            settings.plex_token.get_secret_value(),
            settings.plex_music_section,
            PurePosixPath(settings.plex_music_root),
        ).tracks()
    except SectionInterditeError as e:
        _fail(f"Bibliothèque refusée : {e}", 2)
    except (requests.RequestException, PlexApiException) as e:
        _fail(f"Plex en erreur ({type(e).__name__})", 1)
    with _db(settings) as conn:
        try:
            sync = synchroniser_bibliotheque(conn, tracks, _now())
        except BibliothequeVideError:
            _fail("Plex n'a renvoyé aucun titre : rien n'a été modifié", 1)
        n_artists = conn.execute(
            "SELECT COUNT(DISTINCT artiste_id) FROM titres WHERE provenance = 'bibliotheque'"
        ).fetchone()[0]
        _record(
            conn,
            "bibliotheque",
            True,
            {"titres": sync.n_tracks, "artistes": n_artists, "retirés": sync.n_removed},
        )
    _echo(
        [
            f"Bibliothèque Plex : {_n(sync.n_tracks)} titres, {_n(n_artists)} artistes "
            f"({_n(sync.n_added)} ajoutés, {_n(sync.n_changed)} modifiés, "
            f"{_n(sync.n_removed)} retirés)"
        ]
    )
