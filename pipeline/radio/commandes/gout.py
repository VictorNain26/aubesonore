"""Le modèle de goût : entraînement et notes."""

from radio.commandes import commun
from radio.commandes.commun import (
    _db,
    _dec,
    _echo,
    _editorial,
    _ligne_attente,
    _n,
    _now,
    _record,
    _stage,
    app,
)
from radio.gout.exemples import ExemplesManquantsError
from radio.gout.modele import (
    RapportGout,
    attente,
    entraine_sur,
    entrainer,
    renoter,
    votes_count,
    votes_digest,
)


def _lignes_gout(r: RapportGout) -> list[str]:
    c = r.counts
    verdict = "promu" if r.promoted else "non promu"
    return [
        f"Exemples : bibliothèque {_n(c['library'])}, oui {_n(c['vote_yes'])}, "
        f"non {_n(c['vote_no'])}, fond {_n(c['fond'])} ; "
        f"{_n(r.n_votes_unmeasured)} votes sans empreinte",
        f"Examen : {_n(r.n_exam)} votes, AUC {_dec(r.new_auc)} (modèle en service : "
        f"{_dec(r.current_auc)})",
        f"Modèle n°{r.modele_id} : {verdict} — {r.verdict}",
    ]


@app.command("gout")
@_stage("gout")
def gout() -> None:
    """Entraîne le modèle quand ses exemples ont changé (votes, dépôts mesurés), puis note les
    dépôts en attente."""
    settings = commun._settings()
    cfg = _editorial(settings).gout
    models_dir = settings.dossier_modeles
    lines = []
    with _db(settings) as conn:
        if votes_digest(conn) == entraine_sur(conn):
            lines.append(
                f"Ni vote ni dépôt nouveau ({_n(votes_count(conn))} votes) : pas de réentraînement"
            )
        else:
            try:
                lines += _lignes_gout(entrainer(conn, models_dir, cfg, _now()))
            except ExemplesManquantsError:
                # Au démarrage, avant le premier dépôt mesuré : rien à noter, et ce n'est pas
                # une panne.
                lines.append("Pas encore de dépôt mesuré : aucun modèle à entraîner")
        modele_id = renoter(conn, models_dir, cfg)
        waiting = attente(conn)
        _record(
            conn,
            "gout",
            True,
            {
                "modèle en service": modele_id,
                "dépôts notés": waiting.n if waiting else 0,
                "retenus": waiting.retenu if waiting else 0,
                "nouveautés sous le plancher": waiting.sous_plancher if waiting else 0,
            },
        )
    if modele_id is None:
        lines.append("Aucun modèle en service : dépôts non notés")
    else:
        lines.append(f"Dépôts notés par le modèle n°{modele_id}")
        if waiting is not None:
            lines.append(_ligne_attente(waiting))
    _echo(lines)
