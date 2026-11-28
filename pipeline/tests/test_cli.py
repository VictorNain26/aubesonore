import fcntl
import logging
import threading
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest
import requests
from click.testing import Result
from plexapi.exceptions import Unauthorized
from typer.testing import CliRunner

import radio.commandes as commandes
from radio.mesures import musicnn
from radio.socle.config import Settings
from radio.socle.db import connect
from radio.socle.epingles import ModelError
from radio.socle.rapports import last_stages
from radio.sources.plex import PlexTrack, SectionInterditeError

runner = CliRunner()


class FakePlex:
    def __init__(self, tracks: list[PlexTrack]) -> None:
        self._tracks = tracks

    def tracks(self) -> list[PlexTrack]:
        return self._tracks


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "editorial.toml").write_text("")
    settings = Settings(
        _env_file=None,
        plex_token="tok",
        plex_music_section="Musique",
        RADIO_DATA_DIR=tmp_path / "data",
        RADIO_CONFIG_DIR=cfg,
    )
    monkeypatch.setattr(commandes.commun, "_settings", lambda: settings)
    return tmp_path


def test_library_sync_end_to_end(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tracks = [
        PlexTrack("1", "Wire", "Mannequin", "Pink Flag", 157000, 2),
        PlexTrack("2", "Wire", "Nope", "Pink Flag", 100000, 0),
        PlexTrack("3", "The Feelies", "Raised Eyebrows", "Crazy Rhythms", 180000, 0),
    ]
    monkeypatch.setattr(commandes.bibliotheque, "PlexSource", lambda *a: FakePlex(tracks))
    res = runner.invoke(commandes.app, ["bibliotheque"])
    assert res.exit_code == 0, res.output
    assert (
        "Bibliothèque Plex : 3 titres, 2 artistes (3 ajoutés, 0 modifiés, 0 retirés)" in res.stdout
    )
    with closing(connect(env / "data" / "radio.db")) as conn:
        assert [(s, ok, c) for s, _, ok, c in last_stages(conn)] == [
            ("bibliotheque", True, {"titres": 3, "artistes": 2, "retirés": 0})
        ]


def test_a_stage_waits_while_another_command_writes_the_base(
    env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Breaks if two commands can write the base at once, e.g. a Persistent timer catching up
    # after boot while the weekly pass runs.
    monkeypatch.setattr(commandes.bibliotheque, "PlexSource", lambda *a: FakePlex([]))
    results: list[Result] = []
    (env / "data").mkdir()
    with (env / "data" / "radio.lock").open("w") as other_command:
        fcntl.flock(other_command, fcntl.LOCK_EX)
        stage = threading.Thread(
            target=lambda: results.append(runner.invoke(commandes.app, ["bibliotheque"]))
        )
        stage.start()
        stage.join(timeout=1)
        assert stage.is_alive()
        assert not (env / "data" / "radio.db").exists()
    stage.join(timeout=30)
    assert not stage.is_alive()
    # Une bibliothèque vide fait échouer l'étape : elle a bien tourné, et laissé son rapport.
    assert "Plex n'a renvoyé aucun titre" in results[0].output
    with closing(connect(env / "data" / "radio.db")) as conn:
        assert [s[0] for s in last_stages(conn)] == ["bibliotheque"]


def test_missing_config_exits_2(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        commandes.commun,
        "_settings",
        lambda: Settings(_env_file=None, RADIO_CONFIG_DIR=env / "config"),
    )
    res = runner.invoke(commandes.app, ["bibliotheque"])
    assert res.exit_code == 2
    assert "PLEX_TOKEN" in res.output


def test_thousands_are_formatted_in_french() -> None:
    assert commandes.commun._n(3424) == "3\u202f424"
    assert commandes.commun._pct(2900, 3424) == "84,7 %"


def _raise(exc: Exception) -> Callable[..., FakePlex]:
    def plex(*args: object) -> FakePlex:
        raise exc

    return plex


def test_library_guard_error_exits_2(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        commandes.bibliotheque, "PlexSource", _raise(SectionInterditeError("section interdite : X"))
    )
    res = runner.invoke(commandes.app, ["bibliotheque"])
    assert res.exit_code == 2
    assert "Bibliothèque refusée : section interdite : X" in res.output


def test_plex_error_exits_1_with_type_name(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        commandes.bibliotheque, "PlexSource", _raise(Unauthorized("(401) unauthorized"))
    )
    res = runner.invoke(commandes.app, ["bibliotheque"])
    assert res.exit_code == 1
    assert "Plex en erreur (Unauthorized)" in res.output


def test_empty_library_exits_1(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(commandes.bibliotheque, "PlexSource", lambda *a: FakePlex([]))
    res = runner.invoke(commandes.app, ["bibliotheque"])
    assert res.exit_code == 1
    assert "Plex n'a renvoyé aucun titre" in res.output


def test_plex_token_never_leaks(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        _env_file=None,
        plex_token="tok-SECRET-123",
        plex_music_section="Musique",
        RADIO_DATA_DIR=env / "data",
        RADIO_CONFIG_DIR=env / "config",
    )
    monkeypatch.setattr(commandes.commun, "_settings", lambda: settings)
    exc = requests.ConnectionError("http://plex?X-Plex-Token=tok-SECRET-123")
    monkeypatch.setattr(commandes.bibliotheque, "PlexSource", _raise(exc))
    res = runner.invoke(commandes.app, ["bibliotheque"])
    assert res.exit_code == 1
    assert "Plex en erreur (ConnectionError)" in res.output
    assert "tok-SECRET-123" not in res.output


def test_urllib3_logs_are_silenced(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # urllib3 à WARNING peut journaliser l'URL complète, jeton compris.
    urllib3_logger = logging.getLogger("urllib3")
    monkeypatch.setattr(urllib3_logger, "level", logging.NOTSET)
    monkeypatch.setattr(commandes.bibliotheque, "PlexSource", lambda *a: FakePlex([]))
    runner.invoke(commandes.app, ["bibliotheque"])
    assert urllib3_logger.level == logging.ERROR


def test_signals_refuses_a_bad_model(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def bad(path: Path) -> object:
        raise ModelError("somme de contrôle inattendue : m.pb")

    monkeypatch.setattr(commandes.empreintes, "EffnetEmbedder", bad)
    res = runner.invoke(commandes.app, ["empreintes"])
    assert res.exit_code == 2
    assert "Modèle EffNet refusé : somme de contrôle inattendue" in res.output


def _stages(env: Path) -> list[tuple[str, bool, dict[str, object]]]:
    with commandes.commun._db(commandes.commun._settings()) as conn:
        return [(s, ok, counts) for s, _, ok, counts in last_stages(conn)]


def test_the_removed_commands_are_gone(env: Path) -> None:
    # Le circuit sans Deezer, Hype Machine, Last.fm ni Soulseek (docs/conception.md §1).
    for gone in ("decouverte", "nouveautes", "favoris", "negatifs", "telechargement"):
        assert runner.invoke(commandes.app, [gone]).exit_code == 2


def test_mesures_refuses_missing_models(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(models_dir: Path) -> None:
        raise ModelError("modèle absent : msd-musicnn-1.pb")

    monkeypatch.setattr(musicnn, "FeatureExtractor", refuse)
    res = runner.invoke(commandes.app, ["mesures"])
    assert res.exit_code == 2
    assert "Modèles de mesure refusés : modèle absent" in res.output
    assert [(s, ok) for s, ok, _ in _stages(env)] == [("mesures", False)]


def test_mesures_names_missing_files_and_fails(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(musicnn, "FeatureExtractor", lambda models_dir: object())
    monkeypatch.setattr(
        musicnn,
        "mesurer_antenne",
        lambda *a: musicnn.RapportMesures(n_todo=2, n_ok=1, missing=["antenne/a.mp3"]),
    )
    res = runner.invoke(commandes.app, ["mesures"])
    assert res.exit_code == 1
    assert "2 à mesurer → 1 mesurés, 0 illisibles, 1 fichiers absents" in res.output
    assert "  absent : antenne/a.mp3" in res.output
    assert _stages(env) == [
        (
            "mesures",
            False,
            {"à mesurer": 2, "mesurés": 1, "audio illisible": 0, "fichiers absents": 1},
        )
    ]
