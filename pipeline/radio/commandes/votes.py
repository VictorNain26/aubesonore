"""Les votes : le tirage de la semaine et la page de vote."""

import numpy as np
import typer
import uvicorn

from radio.commandes import commun
from radio.commandes.commun import (
    _db,
    _editorial,
    _fail,
    _n,
    _now,
    _record,
    _stage,
    app,
)
from radio.votes.acces import AccessVerifier
from radio.votes.page import create_app
from radio.votes.tirage import (
    AucuneNoteError,
    AucunModeleEnServiceError,
    BulletinsEnAttenteError,
    tirer_bulletins,
)


@app.command("tirage")
@_stage("tirage")
def tirage() -> None:
    """Tire la sélection de la semaine : examen à parts égales par famille, leçon par
    incertitude."""
    settings = commun._settings()
    editorial = _editorial(settings)
    v = editorial.votes
    with _db(settings) as conn:
        try:
            sel = tirer_bulletins(
                conn,
                np.random.default_rng(),
                v.examen_par_tirage,
                v.lecon_par_tirage,
                _now(),
                floor=editorial.gout.planchers,
            )
        except BulletinsEnAttenteError as e:
            _record(conn, "tirage", True, {"en attente de vote": e.n})
            typer.echo(f"{_n(e.n)} titres encore en attente de vote : pas de nouvelle sélection")
            return
        except AucunModeleEnServiceError:
            # Sur la base neuve, avant le premier dépôt mesuré (docs/conception.md §4) : la passe
            # continue jusqu'à `antenne`, qui fait tourner les repères.
            _record(conn, "tirage", True, {"modèle en service": None})
            typer.echo("Aucun modèle en service : pas de sélection cette semaine")
            return
        except AucuneNoteError:
            # Au démarrage, ou une semaine sans dépôt : rien à faire écouter, pas une panne.
            _record(conn, "tirage", True, {"dépôts notés": 0})
            typer.echo("Aucun dépôt noté : pas de sélection cette semaine")
            return
        _record(
            conn,
            "tirage",
            True,
            {"examen": len(sel.exam), "leçon": len(sel.lesson), "dépôts": sel.n_batch},
        )
    if sel.tirage_id is None:
        typer.echo("Rien à présenter : tous les dépôts notés ont déjà été présentés")
        return
    typer.echo(
        f"Sélection n°{sel.tirage_id} (modèle n°{sel.modele_id}) : "
        f"{_n(len(sel.exam))} d'examen parmi {_n(sel.n_batch)} dépôts en attente, "
        f"{_n(len(sel.lesson))} de leçon"
    )


@app.command("page-votes")
def page_votes() -> None:
    """Sert la page de vote en local ; le tunnel Cloudflare la publie derrière Access."""
    settings = commun._settings()
    team, aud = settings.cf_access_team_domain, settings.cf_access_aud
    if not team or not aud:
        _fail("CF_ACCESS_TEAM_DOMAIN et CF_ACCESS_AUD doivent être définis dans .env", 2)
    web = create_app(
        settings.db_path,
        AccessVerifier(team, aud),
        settings.dossier_depots,
        settings.azuracast_media_dir,
    )
    uvicorn.run(web, host=settings.votes_host, port=settings.votes_port)
