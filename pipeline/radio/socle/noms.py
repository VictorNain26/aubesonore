"""Noms normalisés et clé de dédoublonnage : deux écritures d'un même artiste ou d'un même titre
donnent la même clé.

`normalize` retire accents latins, casse, ponctuation, « feat. » et les qualificatifs qui désignent
le même enregistrement (remaster, explicit, version album…). `dedupe_key` est plus large : deux
versions d'un même titre (« Song », « Song (Remastered 2011) », « Song - Radio Edit ») ne donnent
qu'une clé.
"""

import re
import unicodedata

# Qualificatifs qui désignent le MÊME enregistrement (tout leur contenu doit correspondre) :
# années/remaster, explicit, version album/single/lp, original mix, bonus track, feat./ft.
# « with » est exclu : « (with Strings) »/« (with the LSO) » peuvent désigner une autre version.
# « original » seul ou « original version » aussi : ils s'opposent à un réenregistrement, seul
# « Original Mix » est inoffensif. Tout le reste (live, remix, mix, edit, instrumental, acoustic,
# demo, mono, version X, part N) est conservé.
_HARMLESS = re.compile(
    r"(?:\d{4}\s+)?(?:digital(?:ly)?\s+)?remaster(?:ed)?(?:\s+(?:version|edition))?(?:\s+\d{4})?"
    r"|explicit(?:\s+version)?"
    r"|(?:album|single|lp)\s+version"
    r"|original\s+mix"
    r"|bonus\s+track"
    # feat. : s'arrête avant un tiret (simple, demi-cadratin, cadratin) précédé d'une espace,
    # « : » ou « / », pour ne pas avaler « (feat. X - Live) ».
    r"|(?:feat\.?|ft\.?|featuring)\s(?:(?!\s[-\N{EN DASH}\N{EM DASH}]|[:/]).)+"
)
_BRACKETS = re.compile(r"\(([^)]*)\)|\[([^\]]*)\]")
# Tiret, demi-cadratin ou cadratin : seul un suffixe inoffensif est retiré ensuite.
_DASH_SUFFIX = re.compile(r"\s[-\N{EN DASH}\N{EM DASH}]\s(.*)$")
# S'arrête au premier "(", "[", ":", "/", demi-cadratin, cadratin ou " -" qui suit, pour ne
# jamais avaler un qualificatif gardé (ex. "Song feat. X (Live)" -> seul "feat. X" est retiré,
# "(Live)" reste pour _debracket). Un tiret collé ("Jay-Z") ne coupe pas : il faut une espace
# devant.
_FEAT = re.compile(
    r"\s(?:feat\.|featuring)\s[^()\[\]:/\N{EN DASH}\N{EM DASH}]*?"
    r"(?=\s*(?:[(\[:/\N{EN DASH}\N{EM DASH}]|\s-\s?|$))"
)
_PUNCT = re.compile(r"[^\w\s]|_")
_SPACES = re.compile(r"\s+")
_LATIN_MAX = 0x250  # au-delà : pas un alphabet latin, on ne touche pas aux marques combinantes.

_GROUPS = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
_DASH_TAIL = re.compile(
    r"\s[-\N{EN DASH}\N{EM DASH}]\s.*\b(?:remaster\w*|edit|version)\b.*$", re.IGNORECASE
)
_WORDS = re.compile(r"\b(?:remaster\w*|edit|version)\b", re.IGNORECASE)


def _base(s: str) -> str:
    decomposed = unicodedata.normalize("NFKD", s)
    kept: list[str] = []
    latin_base = False
    for ch in decomposed:
        if unicodedata.combining(ch):
            if latin_base:
                continue  # accent retiré : la lettre de base est latine
            kept.append(ch)  # marque combinante conservée : base non latine
        else:
            kept.append(ch)
            latin_base = ord(ch) < _LATIN_MAX
    recomposed = unicodedata.normalize("NFC", "".join(kept))
    return recomposed.casefold().replace("&", " and ")


def _is_harmless(content: str) -> bool:
    return _HARMLESS.fullmatch(_base(content).strip()) is not None


def _finish(s: str) -> str:
    s = _SPACES.sub(" ", _PUNCT.sub(" ", s)).strip()
    return s[4:] if s.startswith("the ") else s


def _debracket(s: str) -> str:
    def repl(m: re.Match[str]) -> str:
        content = m.group(1) if m.group(1) is not None else m.group(2)
        if _is_harmless(content):
            return " "
        return " " + content.strip() + " "

    return _BRACKETS.sub(repl, s)


def _de_dash(s: str) -> str:
    m = _DASH_SUFFIX.search(s)
    if m and _is_harmless(m.group(1)):
        return s[: m.start()]
    return s


def normalize(s: str) -> str:
    base = _base(s)
    no_feat = _FEAT.sub(" ", base)
    no_brackets = _debracket(no_feat)
    no_dash = _de_dash(no_brackets)
    return _finish(no_dash)


def dedupe_key(artist: str, title: str) -> str:
    t = _WORDS.sub(" ", _DASH_TAIL.sub("", _GROUPS.sub(" ", title)))
    # Un titre fait seulement de crochets (« (Interlude) ») garde ses mots.
    nt = normalize(t) or normalize(title)
    return f"{normalize(artist)}|{nt}"
