"""
GhostCopilot RAG Context Store — IC-04 implementation.

Public API (matches INTERFACES.md IC-04):

    load_context(resume_text, jd_text) -> context_id: str
    retrieve_relevant(context_id, query, top_k=3) -> list[str]
    get_system_prompt(context_id, query="") -> str

All data is stored in a single SQLite file at DB_PATH.
sqlite-vec provides HNSW vector similarity search as a SQLite extension.
WAL mode enables concurrent reads without locking (AC5).
"""

import logging
import sqlite3
import uuid
from pathlib import Path
from typing import Optional

from .chunker import chunk_text
from .embedder import Embedder
from .prompts import build_system_prompt

logger = logging.getLogger(__name__)

# Database file — created automatically on first use
DB_PATH = Path("./data/ghostcopilot.db")

_SCHEMA_PATH = Path(__file__).parent / "schema.sql"


# ── Connection helper ──────────────────────────────────────────────────────────

def _get_conn() -> sqlite3.Connection:
    """
    Open (or create) the SQLite database with sqlite-vec loaded.
    WAL mode is set in schema.sql via PRAGMA.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row

    # Load sqlite-vec extension
    conn.enable_load_extension(True)
    try:
        import sqlite_vec
        sqlite_vec.load(conn)
    except Exception as exc:
        logger.error(
            "sqlite-vec failed to load: %s\n"
            "Install with: pip install sqlite-vec",
            exc,
        )
        raise

    # Apply schema (idempotent — uses CREATE IF NOT EXISTS)
    schema_sql = _SCHEMA_PATH.read_text()
    conn.executescript(schema_sql)
    conn.commit()
    return conn


# ── IC-04 functions ────────────────────────────────────────────────────────────

def load_context(resume_text: str, jd_text: str) -> str:
    """
    IC-04: Embed and store resume + JD chunks.

    Returns:
        context_id (UUID string) — used in all subsequent calls.
    """
    context_id = str(uuid.uuid4())
    embedder = Embedder()
    conn = _get_conn()

    try:
        # Insert context record
        conn.execute(
            "INSERT INTO contexts (id, resume_text, jd_text) VALUES (?, ?, ?)",
            (context_id, resume_text, jd_text),
        )

        # Build chunk list: (source, text)
        resume_chunks = [("resume", c) for c in chunk_text(resume_text)]
        jd_chunks = [("jd", c) for c in chunk_text(jd_text)]
        all_chunks = resume_chunks + jd_chunks

        if not all_chunks:
            conn.commit()
            logger.warning("load_context: no chunks produced for context %s", context_id)
            return context_id

        texts = [c[1] for c in all_chunks]
        embeddings = embedder.embed(texts)  # shape (N, 384)

        for i, ((source, text), emb) in enumerate(zip(all_chunks, embeddings)):
            chunk_id = str(uuid.uuid4())
            conn.execute(
                "INSERT INTO chunks (id, context_id, source, text, chunk_index) "
                "VALUES (?, ?, ?, ?, ?)",
                (chunk_id, context_id, source, text, i),
            )
            # sqlite-vec uses the chunks table rowid to link; we use chunk_index
            # as the vec0 rowid so we can JOIN on it later.
            conn.execute(
                "INSERT INTO chunk_vectors (rowid, embedding) VALUES (?, ?)",
                (i, emb.tolist()),
            )

        conn.commit()
        logger.info(
            "load_context: stored %d chunks for context %s", len(all_chunks), context_id
        )
        return context_id

    finally:
        conn.close()


def retrieve_relevant(
    context_id: str,
    query: str,
    top_k: int = 3,
) -> list[str]:
    """
    IC-04: Return the top_k most relevant text chunks for `query`.

    Uses cosine similarity via sqlite-vec.
    Falls back to returning the first top_k chunks if vec search fails.
    """
    embedder = Embedder()
    query_vec = embedder.embed_one(query)
    conn = _get_conn()

    try:
        rows = conn.execute(
            """
            SELECT c.text, v.distance
            FROM chunk_vectors v
            JOIN chunks c ON c.chunk_index = v.rowid
            WHERE c.context_id = ?
              AND vec_distance_cosine(v.embedding, ?) IS NOT NULL
            ORDER BY v.distance
            LIMIT ?
            """,
            (context_id, query_vec.tolist(), top_k),
        ).fetchall()

        if rows:
            return [row["text"] for row in rows]

        # Fallback: return first top_k chunks in insertion order
        logger.warning(
            "retrieve_relevant: vec search returned no results for context %s, "
            "falling back to ordered chunks",
            context_id,
        )
        fallback = conn.execute(
            "SELECT text FROM chunks WHERE context_id = ? "
            "ORDER BY chunk_index LIMIT ?",
            (context_id, top_k),
        ).fetchall()
        return [row["text"] for row in fallback]

    finally:
        conn.close()


def get_system_prompt(context_id: str, query: str = "") -> str:
    """
    IC-04: Build the full LLM system prompt with resume + JD + RAG context.

    If `query` is provided, retrieves relevant chunks and injects them.
    """
    conn = _get_conn()
    try:
        row = conn.execute(
            "SELECT resume_text, jd_text FROM contexts WHERE id = ?",
            (context_id,),
        ).fetchone()
    finally:
        conn.close()

    if not row:
        logger.warning("get_system_prompt: context_id %s not found", context_id)
        return build_system_prompt("", "")

    resume_text = row["resume_text"] or ""
    jd_text = row["jd_text"] or ""

    rag_context = ""
    if query:
        chunks = retrieve_relevant(context_id, query, top_k=3)
        rag_context = "\n\n".join(chunks)

    return build_system_prompt(resume_text, jd_text, rag_context)
