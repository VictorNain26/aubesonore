import sqlite3
from pathlib import Path

from radio.votes.suivi import load_suivi, suivi_lines
from tests.model_factory import add_vote, as_news, make_model_db, serve_scores


def _db(tmp_path: Path) -> sqlite3.Connection:
    conn = make_model_db(tmp_path)
    serve_scores(conn)
    as_news(conn, 300600, 399999)  # les rejetés des artistes 6 à 11 sont des nouveautés
    return conn


def test_the_flow_of_each_family_from_depot_to_antenna(tmp_path: Path) -> None:
    conn = _db(tmp_path)
    conn.execute(
        "INSERT INTO antenne VALUES (200600, 'decouvertes', 1, 's', 'antenne/1.mp3', 'd', 'd')"
    )
    conn.execute("INSERT INTO antenne VALUES (200700, 'repos', 2, 't', 'repos/2.mp3', 'd', 'd')")
    conn.commit()
    s = load_suivi(conn)
    flows = {f.famille: f for f in s.flows}
    d = flows["decouvertes"]
    # 120 dépôts (aimés, rejetés 3000 à 3005, fond), 72 notés, 48 retenus, 1 à l'antenne (le
    # titre au repos n'y compte pas).
    assert (d.depots, d.notes, d.retenu, d.on_air) == (120, 72, 48, 1)
    n = flows["nouveautes"]
    assert (n.depots, n.notes, n.retenu, n.on_air) == (24, 24, 0, 0)
    assert s.to_adjust == []
    assert "  decouvertes : 120 → 72 → 48 → 1" in suivi_lines(s)


def test_a_family_clearly_under_the_other_is_named_with_its_rule(tmp_path: Path) -> None:
    conn = _db(tmp_path)
    news = [a * 100 + k for a in range(3006, 3012) for k in range(4)]
    for i, t in enumerate(news):
        add_vote(conn, t, "examen", "oui" if i < 2 else "non")
    discoveries = [a * 100 + k for a in range(2000, 2005) for k in range(4)]
    for i, t in enumerate(discoveries):
        add_vote(conn, t, "examen", "oui" if i < 18 else "non")
    s = load_suivi(conn)
    assert (
        "nouveautes : 2 oui sur 24 votes d'examen, nettement sous le reste "
        "(90 %) : revoir ce qui arrive dans cette famille" in s.to_adjust
    )
    assert not any(a.startswith("decouvertes") for a in s.to_adjust)


def test_a_family_under_twenty_votes_is_not_judged(tmp_path: Path) -> None:
    conn = _db(tmp_path)
    for t in [a * 100 for a in range(3006, 3012)]:
        add_vote(conn, t, "examen", "non")
    for t in [a * 100 + k for a in range(2000, 2005) for k in range(4)]:
        add_vote(conn, t, "examen", "oui")
    assert load_suivi(conn).to_adjust == []
