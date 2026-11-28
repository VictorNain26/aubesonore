import ast
import logging
import shutil
import sqlite3
import threading
import time
from pathlib import Path

import pytest
import requests
from pydantic import ValidationError

from radio.socle.config import REPO_ROOT, Settings, load_editorial
from radio.socle.db import MIGRATIONS, connect
from radio.socle.http import check_status, log_retry

N_MIGRATIONS = len(list(MIGRATIONS.glob("*.sql")))


def test_connect_applies_migrations(tmp_path: Path) -> None:
    conn = connect(tmp_path / "radio.db")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == N_MIGRATIONS
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"artistes", "titres", "empreintes", "antenne", "rapports"} <= names
    assert not names & {"bibliotheque", "rapprochements", "candidats", "telechargements"}
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    conn.close()
    # Rouvrir une base à jour ne rejoue aucune migration (un CREATE TABLE rejoué lèverait).
    again = connect(tmp_path / "radio.db")
    assert again.execute("PRAGMA user_version").fetchone()[0] == N_MIGRATIONS
    again.close()


def test_the_stage_reports_take_the_new_stage_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Breaks if a stage keeps its old name in stage_reports: `radio rapport` would show it next
    # to the new one, and `radio bilan` would not count it in its pass.
    before = tmp_path / "migrations"
    before.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:16]:
        shutil.copy(script, before)
    monkeypatch.setattr("radio.socle.db.MIGRATIONS", before)
    db = tmp_path / "radio.db"
    with connect(db) as conn:
        conn.executemany(
            "INSERT INTO stage_reports (invocation, stage, finished_at, ok, counts) "
            "VALUES ('passe', ?, 't', 1, '{}')",
            [(s,) for s in ("library-sync", "votes-select", "acquire", "antenne", "check")],
        )
    conn.close()
    monkeypatch.setattr("radio.socle.db.MIGRATIONS", MIGRATIONS)
    conn = connect(db)
    stages = [r[0] for r in conn.execute("SELECT stage FROM rapports ORDER BY rapport_id")]
    assert stages == ["bibliotheque", "tirage", "telechargement", "antenne", "bilan"]
    conn.close()


def test_the_new_circuit_starts_from_an_empty_base_and_keeps_the_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Migration 019 : tout était indexé par les identifiants Deezer ; la base repart de zéro, sauf
    # l'historique des étapes.
    before = tmp_path / "migrations"
    before.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:18]:
        shutil.copy(script, before)
    monkeypatch.setattr("radio.socle.db.MIGRATIONS", before)
    db = tmp_path / "radio.db"
    with connect(db) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 18
        conn.execute("INSERT INTO artistes VALUES (83, 'M83')")
        conn.execute("INSERT INTO titres VALUES (101, 83, 'Wait', 'candidat', 'm83|wait', 'd')")
        conn.execute("INSERT INTO votes VALUES (101, 'examen', 'oui', 'd')")
        conn.execute(
            "INSERT INTO rapports (invocation, stage, finished_at, ok, counts) "
            "VALUES ('p', 'antenne', 't', 1, '{}')"
        )
    conn.close()
    monkeypatch.setattr("radio.socle.db.MIGRATIONS", MIGRATIONS)
    conn = connect(db)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == N_MIGRATIONS
    for table in ("artistes", "titres", "votes", "empreintes", "antenne", "notes", "modeles"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table
    assert [tuple(r) for r in conn.execute("SELECT stage FROM rapports")] == [("antenne",)]
    columns = {r[1] for r in conn.execute("PRAGMA table_info(titres)")}
    assert {"provenance", "plex_key", "depot", "famille", "isrc", "file"} <= columns
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()


def test_a_migration_that_breaks_a_foreign_key_is_rolled_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Breaks if a rebuild that loses a parent row is committed: the keys are off during a
    # migration (official table rebuild), so only foreign_key_check sees the orphan.
    scripts = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS, scripts)
    monkeypatch.setattr("radio.socle.db.MIGRATIONS", scripts)
    db = tmp_path / "radio.db"
    connect(db).close()
    name = f"{N_MIGRATIONS + 1:03d}_orpheline.sql"
    (scripts / name).write_text(
        "INSERT INTO empreintes VALUES (999, 'audio_rate', NULL, 'm', 'd');",
        encoding="utf-8",
    )
    with pytest.raises(sqlite3.IntegrityError, match=f"clés étrangères rompues par {name}"):
        connect(db)
    raw = sqlite3.connect(db)
    assert raw.execute("PRAGMA user_version").fetchone()[0] == N_MIGRATIONS
    assert raw.execute("SELECT COUNT(*) FROM empreintes").fetchone()[0] == 0
    raw.close()


def test_failed_migration_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    script = migrations / "001_test.sql"
    script.write_text("CREATE TABLE partial (x INTEGER);\nINSERT INTO missing VALUES (1);\n")
    monkeypatch.setattr("radio.socle.db.MIGRATIONS", migrations)
    db = tmp_path / "radio.db"

    with pytest.raises(sqlite3.OperationalError):
        connect(db)

    check = sqlite3.connect(db)
    names = {r[0] for r in check.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "partial" not in names
    assert check.execute("PRAGMA user_version").fetchone()[0] == 0
    check.close()

    script.write_text("CREATE TABLE partial (x INTEGER);\nINSERT INTO partial VALUES (1);\n")
    conn = connect(db)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    assert [tuple(r) for r in conn.execute("SELECT x FROM partial")] == [(1,)]
    conn.close()


def test_a_migration_running_in_another_process_is_not_replayed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Breaks if user_version is read outside the write lock: the vote page and a pass that start
    # on new code both see the migration pending, and the later one replays it or fails.
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "001_t.sql").write_text("CREATE TABLE t (x INTEGER);\n")
    monkeypatch.setattr("radio.socle.db.MIGRATIONS", migrations)
    db = tmp_path / "radio.db"
    connect(db).close()
    (migrations / "002_ligne.sql").write_text("INSERT INTO t VALUES (2);\n")

    other = sqlite3.connect(db, isolation_level=None)
    other.execute("BEGIN IMMEDIATE")
    other.execute("INSERT INTO t VALUES (2)")
    other.execute("PRAGMA user_version = 2")
    outcome: list[object] = []

    def late() -> None:
        try:
            connect(db).close()
            outcome.append("ok")
        except sqlite3.Error as e:
            outcome.append(e)

    second = threading.Thread(target=late)
    second.start()
    time.sleep(0.5)  # it sees version 1 and waits for the write lock
    other.execute("COMMIT")
    other.close()
    second.join()

    assert outcome == ["ok"]
    check = sqlite3.connect(db)
    assert check.execute("SELECT x FROM t").fetchall() == [(2,)]
    assert check.execute("PRAGMA user_version").fetchone()[0] == 2
    check.close()


@pytest.mark.parametrize(
    ("provenance", "plex_key", "depot", "famille"),
    [
        ("bibliotheque", None, None, None),  # un titre Plex a sa clé Plex
        ("depot", None, "d1", None),  # un dépôt a sa famille
        ("depot", None, None, "decouvertes"),  # et son dossier
        ("depot", "p1", "d1", "decouvertes"),  # mais pas de clé Plex
        ("depot", None, "d1", "fond"),  # famille inconnue
    ],
)
def test_a_title_is_either_from_plex_or_a_depot(
    tmp_path: Path, provenance: str, plex_key: str | None, depot: str | None, famille: str | None
) -> None:
    conn = connect(tmp_path / "radio.db")
    conn.execute("INSERT INTO artistes VALUES (1, 'A', 'a')")
    with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
        conn.execute(
            "INSERT INTO titres (artiste_id, title, dedupe_key, provenance, plex_key, depot, "
            "famille, added_at) VALUES (1, 'T', 'a|t', ?, ?, ?, ?, 'd')",
            (provenance, plex_key, depot, famille),
        )


def test_a_depot_isrc_is_unique(tmp_path: Path) -> None:
    conn = connect(tmp_path / "radio.db")
    conn.execute("INSERT INTO artistes VALUES (1, 'A', 'a')")
    insert = (
        "INSERT INTO titres (artiste_id, title, isrc, dedupe_key, provenance, depot, famille, "
        "added_at) VALUES (1, 'T', 'FRXXX2600001', ?, 'depot', ?, 'decouvertes', 'd')"
    )
    conn.execute(insert, ("a|t", "d1"))
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        conn.execute(insert, ("a|t2", "d2"))


def test_a_removed_title_id_is_never_given_again(tmp_path: Path) -> None:
    # `votes`, `antenne` et `reperes_sortis` gardent l'identifiant d'un titre sans clé étrangère :
    # un titre retiré de Plex ne doit pas léguer le sien à un dépôt.
    conn = connect(tmp_path / "radio.db")
    conn.execute("INSERT INTO artistes VALUES (1, 'A', 'a')")
    insert = (
        "INSERT INTO titres (artiste_id, title, dedupe_key, provenance, depot, famille, "
        "added_at) VALUES (1, 'T', ?, 'depot', ?, 'decouvertes', 'd')"
    )
    first = conn.execute(insert, ("a|t1", "d1")).lastrowid
    conn.execute("DELETE FROM titres WHERE titre_id = ?", (first,))
    assert conn.execute(insert, ("a|t2", "d2")).lastrowid != first


def test_editorial_loads_and_validates(tmp_path: Path) -> None:
    p = tmp_path / "editorial.toml"
    p.write_text("[depots]\ntaille_max_mo = 300\n")
    assert load_editorial(p).depots.taille_max_mo == 300
    p.write_text("[depots]\ntaille_max_mo = 5000\n")
    with pytest.raises(ValidationError):
        load_editorial(p)
    p.write_text("[decouverte]\ngraines_par_fournee = 15\n")
    with pytest.raises(ValidationError):  # une section retirée n'est pas ignorée en silence
        load_editorial(p)


def test_shipped_editorial_is_valid() -> None:
    load_editorial(REPO_ROOT / "config" / "editorial.toml")


def test_env_example_copied_as_is_gives_the_defaults() -> None:
    s = Settings(_env_file=REPO_ROOT / ".env.example")
    assert s.plex_token is None and s.depots_dir is None
    assert s.cf_access_team_domain is None
    assert s.azuracast_media_dir == Settings.model_fields["azuracast_media_dir"].default


def test_retry_hook_logs_no_arguments(caplog: pytest.LogCaptureFixture) -> None:
    class Details:
        name = "radio.sources.lastfm.LastfmClient._call"
        caused_by = RuntimeError("https://x?api_key=SECRET")
        retry_num = 2
        args = ("SECRET",)
        kwargs = {"api_key": "SECRET"}  # noqa: RUF012

    with caplog.at_level(logging.WARNING):
        log_retry(Details())  # type: ignore[arg-type]
    assert "SECRET" not in caplog.text
    assert "RuntimeError" in caplog.text and "attempt 2" in caplog.text


def test_tests_never_reach_the_real_data_dir() -> None:
    assert Settings(_env_file=None).data_dir != REPO_ROOT / "data"


def test_paths_derive_from_the_two_directories(tmp_path: Path) -> None:
    # Les modèles entraînés vivent sous data_dir, à part des poids MTG de models_dir : une
    # sauvegarde de data_dir les emporte, un retéléchargement des poids ne les touche pas.
    s = Settings(_env_file=None, RADIO_DATA_DIR=tmp_path / "data", RADIO_MODELS_DIR=tmp_path / "w")
    assert s.db_path == tmp_path / "data" / "radio.db"
    assert s.dossier_modeles == tmp_path / "data" / "models"
    assert s.dossier_depots == tmp_path / "data" / "depots"
    assert s.effnet_model == tmp_path / "w" / "discogs-effnet-bs64-1.pb"


class _Down(Exception):
    pass


class _Refused(Exception):
    pass


@pytest.mark.parametrize(
    ("status", "raised"),
    [(200, None), (204, None), (404, _Refused), (413, _Refused), (429, _Down), (500, _Down)],
)
def test_check_status_sorts_outages_from_refusals(
    status: int, raised: type[Exception] | None
) -> None:
    r = requests.Response()
    r.status_code = status
    if raised is None:
        check_status(r, _Down, _Refused)
        return
    with pytest.raises(raised, match=f"^HTTP {status}$"):
        check_status(r, _Down, _Refused)


def test_core_imports_no_other_layer() -> None:
    # core est la couche du bas : les sources, l'acquisition, l'antenne et le modèle s'appuient
    # sur elle, jamais l'inverse.
    upward = {
        f"{path.name}: {name}"
        for path in (REPO_ROOT / "radio" / "socle").glob("*.py")
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.Import | ast.ImportFrom)
        for name in (
            [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
        )
        if name.startswith("radio.") and not name.startswith("radio.socle")
    }
    assert upward == set()
