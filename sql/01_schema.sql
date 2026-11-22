-- Skema P1: StatsBomb open data
-- Idempoten: aman dijalankan berulang.

CREATE TABLE IF NOT EXISTS competitions (
    competition_id   INTEGER NOT NULL,
    season_id        INTEGER NOT NULL,
    competition_name TEXT    NOT NULL,
    season_name      TEXT    NOT NULL,
    PRIMARY KEY (competition_id, season_id)
);

CREATE TABLE IF NOT EXISTS teams (
    team_id   INTEGER PRIMARY KEY,
    team_name TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS players (
    player_id   INTEGER PRIMARY KEY,
    player_name TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS matches (
    match_id       INTEGER PRIMARY KEY,
    competition_id INTEGER NOT NULL,
    season_id      INTEGER NOT NULL,
    match_date     DATE,
    kick_off       TIME,
    home_team_id   INTEGER REFERENCES teams(team_id),
    away_team_id   INTEGER REFERENCES teams(team_id),
    home_score     INTEGER,
    away_score     INTEGER,
    stadium        TEXT,
    referee        TEXT
);

CREATE TABLE IF NOT EXISTS lineups (
    match_id     INTEGER NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    team_id      INTEGER NOT NULL REFERENCES teams(team_id),
    player_id    INTEGER NOT NULL REFERENCES players(player_id),
    shirt_number INTEGER,
    position     TEXT,
    minutes      INTEGER,
    PRIMARY KEY (match_id, player_id)
);

-- Migrasi idempoten untuk database yang dibuat sebelum kolom minutes ada.
ALTER TABLE lineups ADD COLUMN IF NOT EXISTS minutes INTEGER;

CREATE TABLE IF NOT EXISTS events (
    event_uuid        TEXT PRIMARY KEY,
    match_id          INTEGER NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    index_in_match    INTEGER,
    period            INTEGER,
    minute            INTEGER,
    second            INTEGER,
    event_type        TEXT,
    possession        INTEGER,
    play_pattern      TEXT,
    team_id           INTEGER,
    player_id         INTEGER,
    location_x        DOUBLE PRECISION,
    location_y        DOUBLE PRECISION,
    end_location_x    DOUBLE PRECISION,
    end_location_y    DOUBLE PRECISION,
    duration          DOUBLE PRECISION,
    under_pressure    BOOLEAN,
    body_part         TEXT,
    pass_outcome      TEXT,
    shot_outcome      TEXT,
    shot_statsbomb_xg DOUBLE PRECISION,
    raw               JSONB NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_match  ON events(match_id);
CREATE INDEX IF NOT EXISTS idx_events_type   ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_events_player ON events(player_id);

CREATE TABLE IF NOT EXISTS shots (
    event_uuid   TEXT PRIMARY KEY REFERENCES events(event_uuid) ON DELETE CASCADE,
    match_id     INTEGER NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    team_id      INTEGER,
    player_id    INTEGER,
    minute       INTEGER,
    period       INTEGER,
    location_x   DOUBLE PRECISION,
    location_y   DOUBLE PRECISION,
    statsbomb_xg DOUBLE PRECISION,
    outcome      TEXT,
    body_part    TEXT,
    technique    TEXT,
    first_time   BOOLEAN,
    under_pressure BOOLEAN
);

CREATE INDEX IF NOT EXISTS idx_shots_match ON shots(match_id);

-- Migrasi idempoten: kolom period ditambahkan setelah tabel pernah dibuat.
-- Adu penalti (period 5) harus dikeluarkan dari agregat xG pertandingan.
ALTER TABLE shots ADD COLUMN IF NOT EXISTS period INTEGER;

CREATE TABLE IF NOT EXISTS passes (
    event_uuid      TEXT PRIMARY KEY REFERENCES events(event_uuid) ON DELETE CASCADE,
    match_id        INTEGER NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    team_id         INTEGER,
    player_id       INTEGER,
    recipient_id    INTEGER,
    minute          INTEGER,
    location_x      DOUBLE PRECISION,
    location_y      DOUBLE PRECISION,
    end_location_x  DOUBLE PRECISION,
    end_location_y  DOUBLE PRECISION,
    pass_length     DOUBLE PRECISION,
    pass_angle      DOUBLE PRECISION,
    pass_height     TEXT,
    outcome         TEXT
);

CREATE INDEX IF NOT EXISTS idx_passes_match ON passes(match_id);
