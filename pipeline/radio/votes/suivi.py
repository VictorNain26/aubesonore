"""Suivi des dépôts (docs/conception.md §7.1) : ce que chaque famille apporte, du dépôt à
l'antenne, et les points à ajuster.

- Parcours par famille : dépôts accueillis, notés, retenus, à l'antenne.
- Taux de oui à l'examen par famille, avec son intervalle de Wilson.
- Points à ajuster, chacun nommé avec sa règle : une famille sous l'autre à l'examen, dès
  `MIN_VOTES` votes.
"""

import sqlite3
from dataclasses import dataclass

import numpy as np

from radio.gout.modele import TauxOui, taux_oui

MIN_VOTES = 20


def pct(x: float) -> str:
    return f"{100 * x:.0f} %"


@dataclass(frozen=True)
class Flux:
    famille: str
    depots: int
    notes: int
    retenu: int
    on_air: int


@dataclass(frozen=True)
class Suivi:
    flows: list[Flux]
    by_family: list[tuple[str, TauxOui]]
    to_adjust: list[str]


def flux(conn: sqlite3.Connection) -> list[Flux]:
    rows = conn.execute(
        """
        SELECT t.famille, COUNT(*), COUNT(s.titre_id), COALESCE(SUM(s.retenu), 0),
               COUNT(n.titre_id)
        FROM titres t
        LEFT JOIN notes s USING (titre_id)
        LEFT JOIN antenne n ON n.titre_id = t.titre_id AND n.categorie != 'repos'
        WHERE t.provenance = 'depot'
        GROUP BY t.famille ORDER BY t.famille
        """
    ).fetchall()
    return [Flux(str(r[0]), *(int(x) for x in r[1:])) for r in rows]


def oui_par_famille(conn: sqlite3.Connection) -> list[tuple[str, TauxOui]]:
    """Taux de oui à l'examen par famille : l'examen tire uniformément dans chaque famille, donc il
    juge ce qui arrive, avant le modèle."""
    groups: dict[str, list[int]] = {}
    for famille, vote in conn.execute(
        """
        SELECT t.famille, v.vote FROM votes v JOIN titres t USING (titre_id)
        WHERE v.type = 'examen' AND v.vote != 'passer' AND t.provenance = 'depot'
        """
    ):
        groups.setdefault(str(famille), []).append(int(vote == "oui"))
    rates = {k: taux_oui(np.array(v, dtype=np.int64)) for k, v in groups.items()}
    return [(k, r) for k, r in sorted(rates.items()) if r is not None]


def adjustments(by_family: list[tuple[str, TauxOui]]) -> list[str]:
    """Points à ajuster, chacun avec la règle qui le déclenche."""
    out = []
    for key, r in by_family:
        others = [o for k, o in by_family if k != key]
        if r.n < MIN_VOTES or not others:
            continue
        rest = sum(o.yes for o in others) / sum(o.n for o in others)
        if r.high < rest:
            out.append(
                f"{key} : {r.yes} oui sur {r.n} votes d'examen, nettement sous le reste "
                f"({pct(rest)}) : revoir ce qui arrive dans cette famille"
            )
    return out


def load_suivi(conn: sqlite3.Connection) -> Suivi:
    by_family = oui_par_famille(conn)
    return Suivi(flux(conn), by_family, adjustments(by_family))


def suivi_lines(s: Suivi) -> list[str]:
    lines = ["Parcours des dépôts : accueillis → notés → retenus → à l'antenne"]
    lines += [
        f"  {f.famille} : {f.depots} → {f.notes} → {f.retenu} → {f.on_air}" for f in s.flows
    ] or ["  aucun dépôt"]
    lines.append("Taux de oui à l'examen par famille :")
    lines += [
        f"  {key} : {pct(r.rate)} [{pct(r.low)} - {pct(r.high)}] sur {r.n}"
        for key, r in s.by_family
    ] or ["  aucun vote d'examen sur un dépôt"]
    lines.append("À ajuster :")
    lines += [f"  {a}" for a in s.to_adjust] or ["  rien"]
    return lines
