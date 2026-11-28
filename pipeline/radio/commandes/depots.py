"""Les dépôts reçus avec l'accord de leurs artistes."""

from radio.commandes import commun
from radio.commandes.commun import _db, _echo, _editorial, _n, _now, _record, _stage, app
from radio.depots.accueil import accueillir_depots


@app.command("depots")
@_stage("depots")
def depots() -> None:
    """Accueille les nouveaux dépôts : contrôle du fichier et de sa fiche, doublons écartés ; un
    dépôt refusé part dans depots/refuses/ avec sa raison."""
    settings = commun._settings()
    cfg = _editorial(settings).depots
    with _db(settings) as conn:
        rep = accueillir_depots(conn, settings.dossier_depots, cfg, _now())
        _record(
            conn,
            "depots",
            True,
            {
                "vus": rep.n_seen,
                "accueillis": rep.n_added,
                "refusés": rep.refused.total(),
                "en cours de copie": rep.n_waiting,
            },
        )
    refused = ", ".join(f"{reason} {_n(n)}" for reason, n in rep.refused.most_common())
    _echo(
        [
            f"Dépôts : {_n(rep.n_seen)} nouveaux → {_n(rep.n_added)} accueillis, "
            f"{_n(rep.refused.total())} refusés"
            + (f" ({refused})" if refused else "")
            + f" ; {_n(rep.n_waiting)} en cours de copie, jugés à la passe suivante"
        ]
    )
