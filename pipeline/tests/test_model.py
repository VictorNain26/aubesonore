from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from radio.gout.modele import Attente, attente, entrainer, renoter, taux_oui
from radio.socle.config import GoutConfig
from tests.model_factory import NOW, add_vote, as_news, make_model_db


@pytest.mark.parametrize(
    ("n", "yes", "low", "high"),
    [
        # Intervalle de Wilson à 95 %, forme fermée avec z = 1,96 : les exemples de Newcombe
        # (1998, Statistics in Medicine 17, table I), qui décident des familles « à revoir ».
        (263, 81, 0.2553, 0.3662),
        (148, 15, 0.0624, 0.1605),
        (20, 0, 0.0, 0.1611),  # aucun oui : l'intervalle reste ouvert vers le haut
        (29, 1, 0.0061, 0.1718),
    ],
)
def test_yes_rate_is_the_wilson_interval(n: int, yes: int, low: float, high: float) -> None:
    labels = np.array([1] * yes + [0] * (n - yes), dtype=np.int64)
    rate = taux_oui(labels)
    assert rate is not None and (rate.n, rate.yes) == (n, yes)
    assert (round(rate.low, 4), round(rate.high, 4)) == (low, high)


def test_no_vote_has_no_yes_rate() -> None:
    assert taux_oui(np.zeros(0, dtype=np.int64)) is None


def _scores(conn: Any) -> dict[int, tuple[int, int]]:
    return {
        int(r[0]): (int(r[1]), int(r[2]))
        for r in conn.execute("SELECT titre_id, modele_id, retenu FROM notes")
    }


def _family_of(conn: Any) -> dict[int, str]:
    return {
        int(t): str(f)
        for t, f in conn.execute("SELECT titre_id, famille FROM titres WHERE famille IS NOT NULL")
    }


def test_each_family_keeps_its_best_and_only_pending_depots_are_scored(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    # Les rejetés 3000 à 3005 sont des nouveautés : elles ne disputent pas la coupure des
    # découvertes, aimées, et gardent leur propre quota. Un dépôt déjà traité (sans fichier)
    # n'est plus noté.
    as_news(conn, 300000, 300599)
    conn.execute("UPDATE titres SET file = NULL WHERE titre_id = 200000")
    conn.commit()
    cfg = GoutConfig(retenus_decouvertes=10, retenus_nouveautes=5)
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    scores = _scores(conn)
    assert 200000 not in scores
    assert not any(t >= 400000 or t < 200000 for t in scores)  # ni fond traité, ni bibliothèque
    family = _family_of(conn)
    kept = Counter(family[t] for t, (_, a) in scores.items() if a)
    assert kept == {"decouvertes": 10, "nouveautes": 5}
    artist_of = dict(conn.execute("SELECT titre_id, artiste_id FROM titres"))
    per_artist = Counter(artist_of[t] for t, (_, a) in scores.items() if a)
    assert max(per_artist.values()) == 1  # un titre par artiste, toutes familles confondues
    assert all(t // 100 < 3000 for t, (_, a) in scores.items() if a and family[t] == "decouvertes")


def _retenus_et_sous_plancher(conn: Any) -> tuple[Counter[str], Counter[str]]:
    kept: Counter[str] = Counter()
    sous_plancher: Counter[str] = Counter()
    for famille, accepted, below in conn.execute(
        "SELECT t.famille, s.retenu, s.sous_plancher FROM notes s JOIN titres t USING (titre_id)"
    ):
        kept[str(famille)] += int(accepted)
        sous_plancher[str(famille)] += int(below)
    return +kept, +sous_plancher


def _news_from_both(conn: Any) -> None:
    # 3 artistes aimés (2000 à 2002) et 6 rejetés (3000 à 3005), 4 titres chacun, sont des
    # nouveautés ; le reste est découvertes.
    as_news(conn, 200000, 200299)
    as_news(conn, 300000, 300599)


def test_the_floor_keeps_low_scored_news_off_air_and_counts_them_once_per_artist(
    tmp_path: Path,
) -> None:
    conn = make_model_db(tmp_path)
    _news_from_both(conn)
    cfg = GoutConfig(retenus_decouvertes=100, retenus_nouveautes=100, plancher_nouveautes=0.5)
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    kept, sous_plancher = _retenus_et_sous_plancher(conn)
    # Les aimés passent le plancher, un titre par artiste ; les rejetés restent sous le plancher
    # et sont comptés une fois par artiste, comme ils auraient été retenus.
    assert kept["nouveautes"] == 3
    assert sous_plancher == {"nouveautes": 6}
    assert (
        conn.execute(
            "SELECT MIN(score) >= 0.5 FROM notes JOIN titres USING (titre_id) "
            "WHERE famille = 'nouveautes' AND retenu = 1"
        ).fetchone()[0]
        == 1
    )
    # Les découvertes n'ont pas de plancher : tous leurs artistes entrent (9 aimés, 6 rejetés).
    assert kept["decouvertes"] == 15


def test_a_zero_floor_keeps_every_news_artist(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    _news_from_both(conn)
    cfg = GoutConfig(retenus_decouvertes=100, retenus_nouveautes=100)
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    kept, sous_plancher = _retenus_et_sous_plancher(conn)
    assert kept["nouveautes"] == 9 and not sous_plancher


def test_no_news_above_the_floor_retains_none_and_names_them_all(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    as_news(conn, 300000, 300599)
    cfg = GoutConfig(retenus_decouvertes=10, retenus_nouveautes=100, plancher_nouveautes=0.5)
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    kept, sous_plancher = _retenus_et_sous_plancher(conn)
    assert "nouveautes" not in kept and sous_plancher == {"nouveautes": 6}
    assert kept["decouvertes"] == 10


def test_news_stopped_by_an_exhausted_quota_are_not_counted_as_floored(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    _news_from_both(conn)
    cfg = GoutConfig(retenus_decouvertes=100, retenus_nouveautes=3, plancher_nouveautes=0.5)
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    kept, sous_plancher = _retenus_et_sous_plancher(conn)
    # Les 3 aimés épuisent le quota avant que les rejetés n'atteignent le plancher.
    assert kept["nouveautes"] == 3 and not sous_plancher


def test_floored_news_are_counted_only_up_to_the_quota_left(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    _news_from_both(conn)
    cfg = GoutConfig(retenus_decouvertes=100, retenus_nouveautes=5, plancher_nouveautes=0.5)
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    kept, sous_plancher = _retenus_et_sous_plancher(conn)
    # 3 aimés retenus, 2 places restaient : sans plancher, 2 rejetés seulement seraient entrés.
    assert kept["nouveautes"] == 3 and sous_plancher == {"nouveautes": 2}


def test_a_floored_news_does_not_take_its_artist_away_from_discoveries(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    as_news(conn, 300000, 300599)
    cfg = GoutConfig(retenus_decouvertes=100, retenus_nouveautes=100, plancher_nouveautes=0.5)
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    # Le moins bien noté de chaque artiste rejeté redevient une découverte : ses nouveautés,
    # mieux notées mais sous le plancher, ne doivent pas lui prendre sa place.
    lowest = [
        int(r[0])
        for r in conn.execute(
            "SELECT titre_id FROM notes s JOIN titres t USING (titre_id) "
            "WHERE titre_id BETWEEN 300000 AND 300599 "
            "AND score = (SELECT MIN(score) FROM notes JOIN titres u USING (titre_id) "
            "WHERE u.artiste_id = t.artiste_id)"
        )
    ]
    assert len(lowest) == 6
    conn.executemany(
        "UPDATE titres SET famille = 'decouvertes' WHERE titre_id = ?", [(t,) for t in lowest]
    )
    conn.commit()
    renoter(conn, tmp_path / "models", cfg)
    accepted = {int(r[0]) for r in conn.execute("SELECT titre_id FROM notes WHERE retenu")}
    assert set(lowest) <= accepted
    kept, sous_plancher = _retenus_et_sous_plancher(conn)
    assert "nouveautes" not in kept and sous_plancher == {"nouveautes": 6}


def test_the_waiting_line_counts_the_floored_news(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    as_news(conn, 300600, 300899)
    cfg = GoutConfig(retenus_decouvertes=100, retenus_nouveautes=100, plancher_nouveautes=0.5)
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    # 96 dépôts en attente ; les nouveautés de 3006 à 3008 sont sous le plancher, les 21 artistes
    # des découvertes entrent (12 aimés, 9 rejetés : pas de plancher pour elles).
    assert attente(conn) == Attente(96, 21, 3)


def test_the_first_model_needs_a_depot_to_stand_against(tmp_path: Path) -> None:
    # Au démarrage : la bibliothèque seule n'a rien contre quoi se détacher.
    from radio.gout.exemples import ExemplesManquantsError

    conn = make_model_db(tmp_path)
    conn.execute("DELETE FROM titres WHERE provenance = 'depot'")
    conn.commit()
    with pytest.raises(ExemplesManquantsError):
        entrainer(conn, tmp_path / "models", GoutConfig(), NOW)
    assert renoter(conn, tmp_path / "models", GoutConfig()) is None


def _in_sample(conn: Any, tmp_path: Path, tid: int) -> float:
    from radio.empreintes.table import charger_empreintes
    from radio.gout.modele import en_service, predict

    current = en_service(conn, tmp_path / "models")
    assert current is not None
    table = charger_empreintes(conn)
    row = np.array([list(table.track_ids).index(tid)], dtype=np.int64)
    return float(predict(current[1], table, row)[0])


def test_a_pending_depot_is_not_scored_by_a_model_that_learned_it_as_a_negative(
    tmp_path: Path,
) -> None:
    # Les dépôts sans vote sont le fond du modèle : noté par ce même modèle, un dépôt le serait sur
    # des données qui l'ont appris comme à rejeter, et sa note baisserait. Il est noté par un
    # modèle qui ne l'a pas vu (validation croisée en 5 plis sur titre_id).
    conn = make_model_db(tmp_path, n_artists=3, per_artist=2)
    cfg = GoutConfig()
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    notes = dict(conn.execute("SELECT titre_id, score FROM notes").fetchall())
    for tid in (200000, 200100, 200200):  # dépôts aimés en attente
        assert notes[tid] > _in_sample(conn, tmp_path, tid)


def test_a_fold_without_other_negatives_is_scored_by_the_model_in_service(
    tmp_path: Path,
) -> None:
    # Un seul dépôt : sans lui, le pli n'a plus de négatif ; le modèle en service le note.
    conn = make_model_db(tmp_path, n_artists=1, per_artist=1)
    conn.execute("DELETE FROM titres WHERE provenance = 'depot' AND titre_id != 200000")
    conn.commit()
    cfg = GoutConfig()
    assert entrainer(conn, tmp_path / "models", cfg, NOW).promoted
    renoter(conn, tmp_path / "models", cfg)
    (score,) = conn.execute("SELECT score FROM notes WHERE titre_id = 200000").fetchone()
    assert score == pytest.approx(_in_sample(conn, tmp_path, 200000))


EXAM_YES, EXAM_NO = (200100, 200200, 200300), (300100, 300200, 300300)


def _exam(conn: Any, no: tuple[int, ...] = EXAM_NO) -> None:
    for t in EXAM_YES:
        add_vote(conn, t, "examen", "oui")
    for t in no:
        add_vote(conn, t, "examen", "non")


def test_a_model_as_good_as_the_serving_one_is_promoted(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    cfg = GoutConfig()
    entrainer(conn, tmp_path / "models", cfg, NOW)
    _exam(conn)
    # Mêmes exemples : les deux modèles classent l'examen sans faute, AUC 1 contre 1. L'égalité
    # suffit (docs/conception.md, « Promotion » : « égale au moins celle du modèle en service »).
    second = entrainer(conn, tmp_path / "models", cfg, NOW)
    assert (second.new_auc, second.current_auc) == (1.0, 1.0)
    assert second.promoted and second.verdict == "AUC d'examen au moins égale"
    assert renoter(conn, tmp_path / "models", cfg) == second.modele_id


def test_a_worse_model_is_kept_out_of_service(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    cfg = GoutConfig()
    first = entrainer(conn, tmp_path / "models", cfg, NOW)
    _exam(conn)
    # Des leçons qui contredisent tout le goût : « non » aux dépôts aimés, « oui » aux rejetés.
    # Elles pèsent plus que la bibliothèque : le second modèle apprend le goût à l'envers.
    for base, exam, vote in ((200000, EXAM_YES, "non"), (300000, EXAM_NO, "oui")):
        for t in range(base, base + 1200):
            if t % 100 < 4 and t not in exam:
                add_vote(conn, t, "lecon", vote)
    second = entrainer(conn, tmp_path / "models", cfg, NOW)
    assert (second.new_auc, second.current_auc) == (0.0, 1.0)
    assert not second.promoted
    assert second.verdict == "AUC d'examen 0,000 < 1,000 (modèle en service)"
    assert renoter(conn, tmp_path / "models", cfg) == first.modele_id
    assert {m for m, _ in _scores(conn).values()} == {first.modele_id}


def test_an_exam_without_both_answers_keeps_the_serving_model(tmp_path: Path) -> None:
    conn = make_model_db(tmp_path)
    cfg = GoutConfig()
    first = entrainer(conn, tmp_path / "models", cfg, NOW)
    _exam(conn, no=())
    # Que des « oui » : aucune AUC, donc rien ne prouve que le nouveau modèle vaut l'ancien.
    second = entrainer(conn, tmp_path / "models", cfg, NOW)
    assert (second.new_auc, second.current_auc) == (None, None)
    assert not second.promoted
    assert second.verdict == (
        "comparaison impossible : l'examen n'a pas à la fois des « oui » et des « non »"
    )
    assert renoter(conn, tmp_path / "models", cfg) == first.modele_id
