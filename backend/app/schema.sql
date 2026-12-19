CREATE TABLE IF NOT EXISTS raw_events (
    source TEXT NOT NULL, symbol TEXT NOT NULL, stream TEXT NOT NULL,
    event_time INTEGER, recv_time INTEGER NOT NULL, seq INTEGER,
    payload TEXT NOT NULL, payload_hash TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS raw_events_uq ON raw_events (source, stream, symbol, recv_time, payload_hash);
CREATE INDEX IF NOT EXISTS raw_events_sym_idx ON raw_events (symbol, recv_time);

CREATE TABLE IF NOT EXISTS trades (
    symbol TEXT NOT NULL, trade_id INTEGER NOT NULL, ts INTEGER NOT NULL, price REAL NOT NULL,
    qty REAL NOT NULL, is_buyer_maker INTEGER NOT NULL, recv_time INTEGER NOT NULL,
    backfilled INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (symbol, trade_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS trades_ts ON trades (symbol, ts);

CREATE TABLE IF NOT EXISTS frames (
    symbol TEXT NOT NULL, interval_ms INTEGER NOT NULL, frame_id INTEGER NOT NULL, ts INTEGER NOT NULL,
    o REAL NOT NULL, h REAL NOT NULL, l REAL NOT NULL, c REAL NOT NULL, v REAL NOT NULL, n INTEGER NOT NULL,
    bid REAL, ask REAL, PRIMARY KEY (symbol, interval_ms, frame_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS frames_ts ON frames (symbol, interval_ms, ts);

CREATE TABLE IF NOT EXISTS gaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, symbol TEXT NOT NULL, from_id INTEGER NOT NULL,
    to_id INTEGER NOT NULL, detected_at INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open', filled_at INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS gaps_uq ON gaps (source, symbol, from_id, to_id);

CREATE TABLE IF NOT EXISTS connection_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, event TEXT NOT NULL, detail TEXT, at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, started_at INTEGER NOT NULL, ended_at INTEGER, symbols TEXT, frame_intervals TEXT
);

CREATE TABLE IF NOT EXISTS drawings (
    id TEXT PRIMARY KEY, symbol TEXT NOT NULL, type TEXT NOT NULL, points TEXT NOT NULL, style TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, deleted INTEGER NOT NULL DEFAULT 0
);
