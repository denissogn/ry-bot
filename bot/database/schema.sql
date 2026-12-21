-- Runs at every start. "IF NOT EXISTS" means existing data is never touched.
-- Changes to tables that already exist are made in migrations.py.

CREATE TABLE IF NOT EXISTS wishlist (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    album_key   TEXT    NOT NULL,
    album       TEXT    NOT NULL,
    artist      TEXT    NOT NULL,
    cover_url   TEXT,
    spotify_url TEXT,
    saved_at    INTEGER NOT NULL,
    UNIQUE (user_id, album_key)
);

CREATE TABLE IF NOT EXISTS battles (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id INTEGER NOT NULL,
    message_id INTEGER,
    author     TEXT    NOT NULL,
    author_id  INTEGER NOT NULL DEFAULT 0,
    album_1    TEXT    NOT NULL,
    album_2    TEXT    NOT NULL,
    url_1      TEXT    NOT NULL,
    url_2      TEXT    NOT NULL,
    cover_1    TEXT,
    cover_2    TEXT,
    ends_at    INTEGER NOT NULL,
    closed     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS battle_votes (
    battle_id INTEGER NOT NULL REFERENCES battles (id) ON DELETE CASCADE,
    user_id   INTEGER NOT NULL,
    choice    INTEGER NOT NULL CHECK (choice IN (1, 2)),
    PRIMARY KEY (battle_id, user_id)
);

CREATE TABLE IF NOT EXISTS daily_albums (
    day       TEXT PRIMARY KEY,
    album_key TEXT NOT NULL
);

-- RYM pages checked by a person with .ry setlink. Never expires.
CREATE TABLE IF NOT EXISTS verified_links (
    kind     TEXT    NOT NULL,
    key      TEXT    NOT NULL,
    url      TEXT    NOT NULL,
    added_by INTEGER NOT NULL,
    added_at INTEGER NOT NULL,
    PRIMARY KEY (kind, key)
);

-- Results of looking for an exact RYM page. url is empty when none is on record.
CREATE TABLE IF NOT EXISTS rym_links (
    kind       TEXT    NOT NULL,
    key        TEXT    NOT NULL,
    url        TEXT,
    has_single INTEGER NOT NULL DEFAULT 0,
    expires_at INTEGER NOT NULL,
    source     TEXT,
    section    TEXT,
    PRIMARY KEY (kind, key)
);

-- Saved replies from the music data services.
CREATE TABLE IF NOT EXISTS api_cache (
    key        TEXT PRIMARY KEY,
    value      TEXT    NOT NULL,
    expires_at INTEGER NOT NULL
);

-- Each person's choices. Everything is off, and private, until they change it.
CREATE TABLE IF NOT EXISTS user_settings (
    user_id         INTEGER PRIMARY KEY,
    tracking        INTEGER NOT NULL DEFAULT 0,
    public_history  INTEGER NOT NULL DEFAULT 0,
    public_wishlist INTEGER NOT NULL DEFAULT 0
);

-- Listening history. Only people who turned tracking on appear here.
CREATE TABLE IF NOT EXISTS plays (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    track_key   TEXT    NOT NULL,
    song        TEXT    NOT NULL,
    artist      TEXT    NOT NULL,
    artists     TEXT    NOT NULL,
    artist_key  TEXT    NOT NULL,
    album       TEXT,
    album_key   TEXT,
    cover_url   TEXT,
    spotify_url TEXT,
    duration    INTEGER,
    played_at   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS plays_by_user ON plays (user_id, played_at);

-- What has been suggested to whom, so suggestions don't repeat.
CREATE TABLE IF NOT EXISTS suggestions (
    user_id   INTEGER NOT NULL,
    album_key TEXT    NOT NULL,
    shown_at  INTEGER NOT NULL,
    PRIMARY KEY (user_id, album_key)
);

CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id      INTEGER PRIMARY KEY,
    daily_channel INTEGER,
    daily_last    TEXT
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
