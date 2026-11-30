from pathlib import Path

import numpy as np
import pytest

from radio.empreintes.table import charger_empreintes
from radio.gout.exemples import (
    FOND,
    LIBRARY,
    VOTE_NO,
    VOTE_YES,
    ExemplesManquantsError,
    build_labels,
    weights,
)
from tests.model_factory import add_vote, make_model_db


def test_categories_and_exam(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path, n_artists=3, per_artist=2)
    add_vote(conn, 200000, "lecon", "oui")
    add_vote(conn, 300000, "lecon", "non")
    add_vote(conn, 300001, "lecon", "passer")
    add_vote(conn, 200100, "examen", "oui")
    add_vote(conn, 300100, "examen", "non")
    table = charger_empreintes(conn)
    lab = build_labels(conn, table, 60)
    # Fond : les 18 dépôts moins les 4 votés ; « passer » laisse le dépôt dans le fond.
    assert lab.train.counts() == {"library": 6, "vote_yes": 1, "vote_no": 1, "fond": 14}
    ids = table.track_ids
    assert ids[lab.exam.rows].tolist() == [200100, 300100]
    assert lab.exam.labels.tolist() == [1, 0]
    assert not set(ids[lab.train.rows].tolist()) & {200100, 300100}
    fond = lab.train.rows[lab.train.categories == FOND]
    assert 300001 in ids[fond].tolist()
    assert (lab.train.labels[lab.train.categories == FOND] == 0).all()
    yes = lab.train.rows[lab.train.categories == VOTE_YES]
    assert ids[yes].tolist() == [200000]


def test_library_weights_follow_plays(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path, n_artists=3, per_artist=2)
    conn.executemany(
        "UPDATE titres SET plays = ? WHERE plex_key = ?",
        [(0, "p0-0"), (100, "p0-1"), (3, "p1-0")],
    )
    conn.commit()
    table = charger_empreintes(conn)
    lab = build_labels(conn, table, 60)
    lib = lab.train.categories == LIBRARY
    weight_of = {
        int(table.track_ids[row]): float(w)
        for row, w in zip(lab.train.rows[lib], lab.train.base_weights[lib], strict=True)
    }
    # 1 + ln(1 + écoutes), plafonné à 4 (library/weights.py) : 0 écoute → 1, 100 → plafond,
    # 3 écoutes → 1 + ln 4.
    assert weight_of[100000] == 1.0
    assert weight_of[100001] == 4.0
    assert weight_of[100010] == pytest.approx(2.386294, abs=1e-6)


def test_a_vote_overrides_the_origin(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path, n_artists=3, per_artist=2)
    add_vote(conn, 100000, "lecon", "non")
    table = charger_empreintes(conn)
    lab = build_labels(conn, table, 60)
    row = int(np.flatnonzero(table.track_ids == 100000)[0])
    i = int(np.flatnonzero(lab.train.rows == row)[0])
    assert (lab.train.categories[i], lab.train.labels[i]) == (VOTE_NO, 0)


def test_exam_window_keeps_the_latest_votes(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path, n_artists=3, per_artist=2)
    add_vote(conn, 200000, "examen", "oui", at="2026-09-24T10:00:00+00:00")
    add_vote(conn, 200001, "examen", "non", at="2026-09-24T11:00:00+00:00")
    add_vote(conn, 200100, "examen", "oui", at="2026-09-24T12:00:00+00:00")
    add_vote(conn, 999, "lecon", "oui")
    table = charger_empreintes(conn)
    lab = build_labels(conn, table, 2)
    assert table.track_ids[lab.exam.rows].tolist() == [200001, 200100]
    assert lab.n_votes_unmeasured == 1
    # Hors fenêtre, un titre d'examen ne s'entraîne pas pour autant.
    assert 200000 not in table.track_ids[lab.train.rows].tolist()


def test_weights_balance_the_classes(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path, n_artists=3, per_artist=2)
    add_vote(conn, 300000, "lecon", "non")
    table = charger_empreintes(conn)
    ds = build_labels(conn, table, 60).train
    w = weights(ds, 0.1)
    assert w[ds.labels == 1].sum() == pytest.approx(1.0)
    assert w[ds.labels == 0].sum() == pytest.approx(1.0)
    fond, no = w[ds.categories == FOND], w[ds.categories == VOTE_NO]
    assert fond[0] / no[0] == pytest.approx(0.1 / 4.0)
    w0 = weights(ds, 0.0)
    assert (w0[ds.categories == FOND] == 0).all()


def test_weights_need_both_classes(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path, n_artists=3, per_artist=2)
    table = charger_empreintes(conn)
    ds = build_labels(conn, table, 60).train
    with pytest.raises(ExemplesManquantsError):
        weights(ds, 0.0)


def test_without_any_depot_there_is_no_negative(tmp_path: Path) -> None:
    # Au démarrage, avant le premier dépôt : rien contre quoi la bibliothèque se détache.
    conn = make_model_db(tmp_path, n_artists=3, per_artist=2)
    conn.execute("DELETE FROM titres WHERE provenance = 'depot'")
    conn.commit()
    ds = build_labels(conn, charger_empreintes(conn), 60).train
    assert ds.counts()["fond"] == 0
    with pytest.raises(ExemplesManquantsError):
        weights(ds, 0.1)


def test_another_version_of_an_exam_title_is_not_trained_on(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path, n_artists=3, per_artist=2)
    library_key = conn.execute(
        "SELECT dedupe_key FROM titres WHERE provenance = 'bibliotheque' ORDER BY titre_id"
    ).fetchone()[0]
    conn.execute("UPDATE titres SET dedupe_key = ? WHERE titre_id = 200000", (library_key,))
    conn.commit()
    add_vote(conn, 200000, "examen", "oui")
    lab = build_labels(conn, charger_empreintes(conn), 60)
    assert lab.train.counts()["library"] == 5
    assert lab.n_votes == 1
