import pytest

from radio.socle.noms import dedupe_key, normalize


@pytest.mark.parametrize(
    ("raw", "norm"),
    [
        ("Love Like Blood - 2007 Remaster", "love like blood"),
        ("Mannequin (2006 Remastered Version)", "mannequin"),
        ("Café Del Mar [Energy 52 Mix]", "cafe del mar energy 52 mix"),
        ("Sorry for Laughing feat. Someone", "sorry for laughing"),
        ("Simon & Garfunkel", "simon and garfunkel"),
        ("The Feelies", "feelies"),
        ("(Interlude)", "interlude"),
        ("  Hey,   Boy!  ", "hey boy"),
        ("Love Story (Taylor's Version)", "love story taylor s version"),
        ("Mannequin - Live", "mannequin live"),
        ("Song (feat. X)", "song"),
        ("Hey Jude (Remastered 2015)", "hey jude"),
        ("Ten Ft. Tall", "ten ft tall"),
        ("A Feat of Strength", "a feat of strength"),
        ("!!!", ""),
        ("Song feat. X (Live)", "song live"),
        ("Song feat. X [Instrumental]", "song instrumental"),
        ("Song feat. X \N{EN DASH} Live", "song live"),
        ("Song feat. X \N{EM DASH} Live", "song live"),
        ("Song feat. X / Live", "song live"),
        ("Song feat. X -Live", "song live"),
        ("Song feat. X: Live", "song live"),
        ("Song feat. Jay-Z", "song"),
        ("Song feat. Jay-Z - Live", "song live"),
        ("Song - 2007 Remaster", "song"),
        ("Song \N{EN DASH} 2007 Remaster", "song"),
        ("Song \N{EM DASH} Remastered", "song"),
    ],
)
def test_normalize(raw: str, norm: str) -> None:
    assert normalize(raw) == norm


@pytest.mark.parametrize(
    "title",
    [
        "Song",
        "Song (Remastered 2011)",
        "Song - Remastered 2011",
        "Song [Radio Edit]",
        "Song - Radio Edit",
        "Song - 2011 Version",
        "Song (Live)",
    ],
)
def test_versions_collapse(title: str) -> None:
    assert dedupe_key("The Band", title) == dedupe_key("Band", "Song")


def test_other_suffixes_stay_distinct() -> None:
    assert dedupe_key("Band", "Song - Live at Leeds") != dedupe_key("Band", "Song")
    assert dedupe_key("Band", "Editions") == "band|editions"


def test_title_made_only_of_brackets_keeps_its_words() -> None:
    assert dedupe_key("A", "(Interlude)") != dedupe_key("A", "(Outro)")
