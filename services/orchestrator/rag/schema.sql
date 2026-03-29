-- GhostCopilot RAG Context Store — SQLite schema
-- Used by services/orchestrator/rag/store.py
-- Loaded automatically on first connection.

PRAGMA journal_mode = WAL;       -- concurrent reads + writes (AC5)
PRAGMA foreign_keys = ON;

-- One row per interview session / context
CREATE TABLE IF NOT EXISTS contexts (
    id           TEXT PRIMARY KEY,
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resume_text  TEXT,
    jd_text      TEXT
);

-- Text chunks (resume and JD split into ~200-word segments)
CREATE TABLE IF NOT EXISTS chunks (
    id           TEXT PRIMARY KEY,
    context_id   TEXT NOT NULL REFERENCES contexts(id) ON DELETE CASCADE,
    source       TEXT NOT NULL CHECK (source IN ('resume', 'jd')),
    text         TEXT NOT NULL,
    chunk_index  INTEGER NOT NULL   -- position within this context (0-based)
);

CREATE INDEX IF NOT EXISTS idx_chunks_context ON chunks(context_id);

-- Vector table (sqlite-vec HNSW)
-- Dimension 384 matches nomic-embed-text-v1 output
CREATE VIRTUAL TABLE IF NOT EXISTS chunk_vectors
    USING vec0(embedding float[384]);
