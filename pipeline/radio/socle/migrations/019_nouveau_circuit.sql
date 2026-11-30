-- Le nouveau circuit (docs/conception.md §1, décision du 2026-11-28) : la radio ne télécharge plus
-- et n'utilise plus Deezer, Hype Machine, Last.fm ni Soulseek. Les titres sont la bibliothèque
-- Plex (section « Musique », que Victor possède) et les dépôts reçus avec l'accord de leurs
-- artistes. Tout était indexé par les identifiants Deezer, avec des empreintes tirées des extraits
-- Deezer : la base repart de zéro. L'ancienne reste dans les sauvegardes, pour l'historique.

DROP TABLE IF EXISTS grille;
DROP TABLE IF EXISTS mesures;
DROP TABLE IF EXISTS reperes_sortis;
DROP TABLE IF EXISTS antenne;
DROP TABLE IF EXISTS telechargements;
DROP TABLE IF EXISTS votes;
DROP TABLE IF EXISTS bulletins;
DROP TABLE IF EXISTS tirages;
DROP TABLE IF EXISTS notes;
DROP TABLE IF EXISTS modeles;
DROP TABLE IF EXISTS empreintes;
DROP TABLE IF EXISTS candidats;
DROP TABLE IF EXISTS graines;
DROP TABLE IF EXISTS fournees;
DROP TABLE IF EXISTS artistes_negatifs;
DROP TABLE IF EXISTS titres;
DROP TABLE IF EXISTS artistes;
DROP TABLE IF EXISTS rapprochements;
DROP TABLE IF EXISTS bibliotheque;

CREATE TABLE artistes (
    artiste_id INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    name_key   TEXT NOT NULL UNIQUE
) STRICT;

-- Un titre est de la bibliothèque (plex_key, plays) ou un dépôt (depot, famille). Le fichier est
-- celui de Plex, ou celui du dépôt tant qu'il n'est ni publié ni effacé.
-- AUTOINCREMENT : un identifiant n'est jamais redonné, car votes, antenne et reperes_sortis le
-- gardent sans clé étrangère (https://www.sqlite.org/autoinc.html).
CREATE TABLE titres (
    titre_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    artiste_id INTEGER NOT NULL REFERENCES artistes (artiste_id),
    title      TEXT NOT NULL,
    album      TEXT NOT NULL DEFAULT '',
    isrc       TEXT,
    duration_s REAL,
    dedupe_key TEXT NOT NULL,
    provenance TEXT NOT NULL CHECK (provenance IN ('bibliotheque', 'depot')),
    plex_key   TEXT UNIQUE,
    plays      INTEGER NOT NULL DEFAULT 0 CHECK (plays >= 0),
    depot      TEXT UNIQUE,
    famille    TEXT CHECK (famille IN ('nouveautes', 'decouvertes')),
    licence    TEXT,
    file       TEXT,
    added_at   TEXT NOT NULL,
    CHECK ((provenance = 'bibliotheque') = (plex_key IS NOT NULL)),
    CHECK ((provenance = 'depot') = (depot IS NOT NULL AND famille IS NOT NULL))
) STRICT;

CREATE UNIQUE INDEX titres_isrc ON titres (isrc) WHERE isrc IS NOT NULL AND provenance = 'depot';
CREATE INDEX titres_cle ON titres (dedupe_key);

CREATE TABLE empreintes (
    titre_id    INTEGER PRIMARY KEY REFERENCES titres (titre_id) ON DELETE CASCADE,
    status      TEXT NOT NULL CHECK (status IN ('ok', 'audio_rate')),
    embedding   BLOB,
    model       TEXT NOT NULL,
    measured_at TEXT NOT NULL,
    CHECK ((status = 'ok') = (embedding IS NOT NULL)),
    CHECK (embedding IS NULL OR length(embedding) = 5120)
) STRICT;

CREATE TABLE modeles (
    modele_id  INTEGER PRIMARY KEY,
    trained_at TEXT NOT NULL,
    file       TEXT NOT NULL,
    promoted   INTEGER NOT NULL CHECK (promoted IN (0, 1)),
    verdict    TEXT NOT NULL,
    params     TEXT NOT NULL,
    metrics    TEXT NOT NULL
) STRICT;

CREATE TABLE notes (
    titre_id      INTEGER PRIMARY KEY REFERENCES titres (titre_id) ON DELETE CASCADE,
    modele_id     INTEGER NOT NULL REFERENCES modeles (modele_id),
    score         REAL NOT NULL CHECK (score >= 0 AND score <= 1),
    retenu        INTEGER NOT NULL CHECK (retenu IN (0, 1)),
    sous_plancher INTEGER NOT NULL DEFAULT 0 CHECK (sous_plancher IN (0, 1))
) STRICT;

CREATE TABLE tirages (
    tirage_id   INTEGER PRIMARY KEY,
    selected_at TEXT NOT NULL,
    modele_id   INTEGER NOT NULL REFERENCES modeles (modele_id)
) STRICT;

CREATE TABLE bulletins (
    titre_id  INTEGER PRIMARY KEY REFERENCES titres (titre_id) ON DELETE CASCADE,
    tirage_id INTEGER NOT NULL REFERENCES tirages (tirage_id),
    type      TEXT NOT NULL CHECK (type IN ('examen', 'lecon')),
    position  INTEGER NOT NULL CHECK (position >= 0),
    retenu    INTEGER NOT NULL DEFAULT 0 CHECK (retenu IN (0, 1)),
    UNIQUE (tirage_id, position)
) STRICT;

-- Sans clé étrangère : un vote n'est jamais perdu.
CREATE TABLE votes (
    titre_id INTEGER PRIMARY KEY,
    type     TEXT NOT NULL CHECK (type IN ('examen', 'lecon')),
    vote     TEXT NOT NULL CHECK (vote IN ('oui', 'non', 'passer')),
    voted_at TEXT NOT NULL
) STRICT;

CREATE TABLE antenne (
    titre_id     INTEGER PRIMARY KEY,
    categorie    TEXT NOT NULL
                 CHECK (categorie IN ('nouveautes', 'decouvertes', 'fond', 'repos', 'reperes')),
    media_id     INTEGER NOT NULL UNIQUE,
    song_id      TEXT NOT NULL,
    path         TEXT NOT NULL UNIQUE,
    published_at TEXT NOT NULL,
    since        TEXT NOT NULL
) STRICT;

CREATE TABLE reperes_sortis (
    titre_id INTEGER PRIMARY KEY,
    left_at  TEXT NOT NULL
) STRICT;

CREATE TABLE mesures (
    titre_id           INTEGER PRIMARY KEY,
    status             TEXT NOT NULL CHECK (status IN ('ok', 'audio_rate')),
    model              TEXT NOT NULL,
    measured_at        TEXT NOT NULL,
    duration_s         REAL,
    danceability       REAL,
    danceability_start REAL,
    danceability_end   REAL,
    energie            REAL,
    energie_start      REAL,
    energie_end        REAL,
    valence            REAL,
    valence_start      REAL,
    valence_end        REAL,
    tempo              REAL,
    tempo_start        REAL,
    tempo_end          REAL,
    CHECK ((status = 'ok') = (
        duration_s IS NOT NULL
        AND danceability IS NOT NULL AND danceability_start IS NOT NULL
        AND danceability_end IS NOT NULL
        AND energie IS NOT NULL AND energie_start IS NOT NULL AND energie_end IS NOT NULL
        AND valence IS NOT NULL AND valence_start IS NOT NULL AND valence_end IS NOT NULL
        AND tempo IS NOT NULL AND tempo_start IS NOT NULL AND tempo_end IS NOT NULL
    ))
) STRICT;

CREATE TABLE grille (
    hour_start REAL NOT NULL,
    song_id    TEXT NOT NULL,
    PRIMARY KEY (hour_start, song_id)
) STRICT;
