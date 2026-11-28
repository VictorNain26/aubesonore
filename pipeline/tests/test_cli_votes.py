import sqlite3
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from pydantic import ValidationError
from typer.testing import CliRunner

import radio.commandes as commandes
from radio.gout.modele import Attente, TauxOui
from radio.socle.config import Settings
from radio.socle.rapports import record_stage
from radio.votes.etat import Etat
from tests.model_factory import make_model_db, serve_scores

runner = CliRunner()


def _settings(tmp_path: Path, **extra: Any) -> Settings:
    cfg = tmp_path / "config"
    cfg.mkdir(exist_ok=True)
    (cfg / "editorial.toml").write_text("")
    return Settings(_env_file=None, RADIO_DATA_DIR=tmp_path / "data", RADIO_CONFIG_DIR=cfg, **extra)


@pytest.fixture
def full(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    s = _settings(
        tmp_path,
        cf_access_team_domain="aube.cloudflareaccess.com",
        cf_access_aud="aud-tag",
    )
    monkeypatch.setattr(commandes.commun, "_settings", lambda: s)
    return tmp_path


def _st(**kw: Any) -> Etat:
    base: dict[str, Any] = {
        "modele_id": 3,
        "exam_auc": 0.8,
        "n_exam": 60,
        "yes": TauxOui(48, 40, 0.70, 0.91),
        "last_exam_vote": "2026-09-20T10:00:00+00:00",
        "pending": 20,
        "last_selection": "2026-09-27T03:40:00+00:00",
        "stale_selection_days": 0,
        "recent_votes": 12,
        "batch": Attente(400, 133, 0),
    }
    base.update(kw)
    return Etat(**base)


def test_status_lines() -> None:
    lines = commandes.exploitation._status_lines(_st(), 7)
    assert "Modèle n°3 : AUC d'examen 0,800 sur 60" in lines
    assert "Taux de oui des retenus : 83,3 % [70,0 % - 91,0 %] sur 48 votes d'examen" in lines
    assert "Dépôts en attente : 133 retenus sur 400 notés" in lines
    lines = commandes.exploitation._status_lines(_st(batch=Attente(400, 133, 5)), 7)
    assert (
        "Dépôts en attente : 133 retenus sur 400 notés, "
        "5 nouveautés écartées sous le plancher de score"
    ) in lines
    none = commandes.exploitation._status_lines(
        _st(modele_id=None, exam_auc=None, n_exam=0, yes=None), 7
    )
    assert none[:2] == [
        "Aucun modèle en service",
        "Taux de oui des retenus : aucun vote d'examen sur la page",
    ]


def test_status_lines_alert_when_the_weekly_pass_seems_to_have_failed() -> None:
    stale = commandes.exploitation._status_lines(_st(pending=0, stale_selection_days=8), 7)
    assert any(
        "ALERTE : aucune sélection depuis 8 jours (passe hebdomadaire en échec ?)" in line
        for line in stale
    )

    fresh = commandes.exploitation._status_lines(_st(pending=0, stale_selection_days=2), 7)
    assert not any("ALERTE : aucune sélection" in line for line in fresh)

    never = commandes.exploitation._status_lines(
        _st(pending=0, last_selection=None, stale_selection_days=None), 7
    )
    assert "ALERTE : aucune sélection encore tirée (passe hebdomadaire en échec ?)" in never

    waiting = commandes.exploitation._status_lines(_st(pending=20, stale_selection_days=8), 7)
    assert not any("ALERTE : aucune sélection" in line for line in waiting)


def test_votes_select_draws_then_waits(full: Path) -> None:
    conn = make_model_db(full / "data")
    serve_scores(conn)
    conn.close()
    res = runner.invoke(commandes.app, ["tirage"])
    assert res.exit_code == 0, res.output
    assert (
        "Sélection n°1 (modèle n°1) : 10 d'examen parmi 96 dépôts en attente, "
        "10 de leçon" in res.output
    )
    res = runner.invoke(commandes.app, ["tirage"])
    assert res.exit_code == 0, res.output
    assert "20 titres encore en attente de vote : pas de nouvelle sélection" in res.output
    stages = (
        sqlite3.connect(full / "data" / "radio.db")
        .execute("SELECT ok, counts FROM rapports WHERE stage = 'tirage' ORDER BY rapport_id")
        .fetchall()
    )
    assert stages == [
        (1, '{"examen": 10, "leçon": 10, "dépôts": 96}'),
        (1, '{"en attente de vote": 20}'),
    ]


def test_votes_select_without_any_scored_depot_is_not_a_failure(full: Path) -> None:
    # Au démarrage, ou une semaine sans dépôt : rien à faire écouter.
    conn = make_model_db(full / "data")
    conn.execute("INSERT INTO modeles VALUES (1, 'd', 'f', 1, 'v', '{}', '{}')")
    conn.commit()
    conn.close()
    res = runner.invoke(commandes.app, ["tirage"])
    assert res.exit_code == 0, res.output
    assert "Aucun dépôt noté : pas de sélection cette semaine" in res.output


def test_votes_select_without_model_is_not_a_failure(full: Path) -> None:
    # Sur la base neuve, avant le premier dépôt mesuré, il n'y a pas de modèle : la passe doit
    # quand même atteindre `antenne`, qui fait tourner les repères.
    make_model_db(full / "data").close()
    res = runner.invoke(commandes.app, ["tirage"])
    assert res.exit_code == 0, res.output
    assert "Aucun modèle en service : pas de sélection cette semaine" in res.output
    row = (
        sqlite3.connect(full / "data" / "radio.db")
        .execute("SELECT ok, counts FROM rapports WHERE stage = 'tirage'")
        .fetchone()
    )
    assert row == (1, '{"modèle en service": null}')


def test_votes_serve_requires_access_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(commandes.commun, "_settings", lambda: _settings(tmp_path))
    res = runner.invoke(commandes.app, ["page-votes"])
    assert res.exit_code == 2
    assert "CF_ACCESS_TEAM_DOMAIN et CF_ACCESS_AUD" in res.output
    with pytest.raises(ValidationError):
        _settings(tmp_path, cf_access_team_domain="https://aube.fr", cf_access_aud="a")


def test_votes_serve_runs_uvicorn_on_loopback(full: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_run(app: Any, host: str, port: int) -> None:
        seen.update(host=host, port=port)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    res = runner.invoke(commandes.app, ["page-votes"])
    assert res.exit_code == 0, res.output
    # Le tunnel Cloudflare et radio-page-votes.service visent 127.0.0.1:8040.
    assert (seen["host"], seen["port"]) == ("127.0.0.1", 8040)


def test_report_prints_the_status(full: Path) -> None:
    make_model_db(full / "data").close()
    res = runner.invoke(commandes.app, ["rapport"])
    assert res.exit_code == 0, res.output
    assert "Aucun modèle en service" in res.output
    assert "Titres en attente de vote : 0 (dernière sélection : aucune)" in res.output


def test_report_shows_the_last_run_of_each_stage(full: Path) -> None:
    conn = make_model_db(full / "data")
    record_stage(conn, "depots", True, {"accueillis": 3})
    record_stage(conn, "antenne", False, {"publiés": 0})
    record_stage(conn, "depots", True, {"accueillis": 7})
    conn.close()
    res = runner.invoke(commandes.app, ["rapport"])
    assert res.exit_code == 0, res.output
    lines = res.output.splitlines()
    assert lines[0] == "Dernières étapes :"
    assert lines[1].startswith("  depots (") and lines[1].endswith(") : accueillis 7")
    assert lines[2].startswith("✗ antenne (")
