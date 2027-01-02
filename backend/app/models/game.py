"""The database owns all session state, distinct from offline dataset tables."""
SCHEMA = """
CREATE TABLE IF NOT EXISTS game_sessions (
    session_id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL,
    question_ids TEXT NOT NULL,
    question_index INTEGER NOT NULL DEFAULT 0,
    total_score INTEGER NOT NULL DEFAULT 0 CHECK(total_score >= 0),
    status TEXT NOT NULL DEFAULT 'playing' CHECK(status IN ('playing','review','finished')),
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS game_question_state (
    session_id TEXT NOT NULL REFERENCES game_sessions(session_id) ON DELETE CASCADE,
    question_id TEXT NOT NULL,
    remaining_ep INTEGER NOT NULL DEFAULT 100 CHECK(remaining_ep >= 0 AND remaining_ep <= 100),
    score_json TEXT,
    PRIMARY KEY(session_id, question_id)
);
CREATE TABLE IF NOT EXISTS game_unlocks (
    session_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    tool TEXT NOT NULL CHECK(tool IN ('inspect','match','terrain')),
    unlock_key TEXT NOT NULL,
    target_id TEXT,
    charged_ep INTEGER NOT NULL CHECK(charged_ep >= 0),
    created_at REAL NOT NULL,
    PRIMARY KEY(session_id, question_id, tool, unlock_key),
    FOREIGN KEY(session_id, question_id) REFERENCES game_question_state(session_id, question_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS game_idempotency (
    session_id TEXT NOT NULL REFERENCES game_sessions(session_id) ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY(session_id, request_id)
);
CREATE TABLE IF NOT EXISTS game_leaderboard (
    round_key TEXT PRIMARY KEY,
    total_score INTEGER NOT NULL CHECK(total_score BETWEEN 0 AND 5000),
    average_error_km REAL NOT NULL CHECK(average_error_km >= 0),
    completed_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS game_leaderboard_order ON game_leaderboard(total_score DESC, average_error_km ASC, completed_at ASC, round_key ASC);
CREATE INDEX IF NOT EXISTS game_sessions_expires ON game_sessions(expires_at);
"""
