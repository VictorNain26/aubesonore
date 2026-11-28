"""Les empreintes EffNet, lues dans les fichiers de la bibliothèque et des dépôts."""

from collections import Counter

from radio.commandes import commun
from radio.commandes.commun import _db, _echo, _fail, _n, _now, _record, _stage, app
from radio.empreintes.calcul import calculer_empreintes
from radio.empreintes.effnet import EffnetEmbedder
from radio.empreintes.table import charger_empreintes
from radio.socle.epingles import ModelError


@app.command("empreintes")
@_stage("empreintes")
def empreintes() -> None:
    """Mesure l'empreinte audio de tous les titres qui ont un fichier (bibliothèque, dépôts)."""
    settings = commun._settings()
    try:
        embedder = EffnetEmbedder(settings.effnet_model)
    except ModelError as e:
        _fail(f"Modèle EffNet refusé : {e}", 2)
    with _db(settings) as conn:
        meas = calculer_empreintes(conn, embedder, _now())
        provenances = Counter(charger_empreintes(conn).provenances)
        _record(
            conn,
            "empreintes",
            True,
            {
                "à mesurer": meas.n_todo,
                "mesurés": meas.n_ok,
                "empreinte ratée": meas.n_audio_failed,
                "fichier absent": meas.n_missing,
            },
        )
    _echo(
        [
            f"Titres : {_n(meas.n_todo)} à mesurer → {_n(meas.n_ok)} mesurés, "
            f"{_n(meas.n_audio_failed)} empreinte ratée, {_n(meas.n_missing)} fichier absent",
            f"Empreintes prêtes : {_n(provenances.total())} titres (bibliothèque "
            f"{_n(provenances['bibliotheque'])}, dépôts {_n(provenances['depot'])})",
        ]
    )
