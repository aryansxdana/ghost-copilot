# MOD-07: RAG Context Store (SQLite + Embeddings)

## Module Identity
- **ID:** MOD-07
- **Status:** NOT_STARTED
- **Dependencies:** MOD-00 (Python env, SQLite available)
- **Dependents:** MOD-08 (orchestrator imports this), MOD-11 (prompt builder uses retrieved chunks)

## Mission
Build a local Retrieval-Augmented Generation (RAG) store using SQLite + sqlite-vec. It embeds the candidate's resume and job description, stores vectors locally, and retrieves the most relevant chunks to inject into the LLM system prompt during an interview.

---

## Context (Self-Contained)

### Why SQLite + sqlite-vec?
- **Zero external services**: No Chroma, Weaviate, or Redis needed
- **Single file database**: Entire context lives in `./data/ghostcopilot.db`
- **sqlite-vec**: Adds HNSW vector similarity search as a SQLite extension
- **In-process**: The orchestrator loads the SQLite file directly — no network calls

### How It Works
```
Candidate pastes resume + JD
       ↓
Text is chunked into ~200-token segments
       ↓
Each chunk is embedded → float32 vector (384 dimensions)
       ↓
Stored in SQLite with sqlite-vec extension
       ↓
During interview: transcript query → top-3 relevant chunks retrieved
       ↓
Injected into LLM system prompt as context
```

### Embedding Model
Use `nomic-embed-text` via `sentence-transformers`:
- 384-dimension embeddings
- Runs on CPU in ~20ms per chunk
- Fits in 500MB RAM

### Interface Contract (IC-04)
```python
def load_context(resume_text: str, jd_text: str) -> str:
    """Returns context_id (UUID string)."""

def retrieve_relevant(context_id: str, query: str, top_k: int = 3) -> list[str]:
    """Returns top_k relevant text chunks."""

def get_system_prompt(context_id: str) -> str:
    """Returns full system prompt with resume + JD summary injected."""
```

---

## Files to Create

```
services/orchestrator/
└── rag/
    ├── __init__.py
    ├── store.py           ← Main RAG interface (implements IC-04)
    ├── embedder.py        ← Text embedding wrapper
    ├── chunker.py         ← Text chunking logic
    ├── schema.sql         ← SQLite schema
    └── prompts.py         ← System prompt templates
```

---

## Implementation Tasks

- [ ] **T1** — Add to `services/orchestrator/requirements.txt`:
  ```
  sentence-transformers>=3.0.0
  sqlite-vec>=0.1.6
  ```

- [ ] **T2** — Create `services/orchestrator/rag/schema.sql`:
  ```sql
  CREATE TABLE IF NOT EXISTS contexts (
      id TEXT PRIMARY KEY,
      created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
      resume_text TEXT,
      jd_text TEXT,
      resume_summary TEXT,
      jd_summary TEXT
  );

  CREATE TABLE IF NOT EXISTS chunks (
      id TEXT PRIMARY KEY,
      context_id TEXT REFERENCES contexts(id),
      source TEXT NOT NULL,  -- 'resume' or 'jd'
      text TEXT NOT NULL,
      chunk_index INTEGER
  );

  CREATE VIRTUAL TABLE IF NOT EXISTS chunk_vectors
  USING vec0(
      embedding float[384]
  );
  ```

- [ ] **T3** — Create `services/orchestrator/rag/chunker.py`:
  ```python
  def chunk_text(text: str, max_tokens: int = 200, overlap: int = 20) -> list[str]:
      """
      Splits text into overlapping chunks of ~max_tokens words.
      Simple word-based chunking (not token-based, but sufficient).
      Returns list of text strings.
      """
      words = text.split()
      chunks = []
      start = 0
      while start < len(words):
          end = min(start + max_tokens, len(words))
          chunks.append(' '.join(words[start:end]))
          start += max_tokens - overlap
      return [c for c in chunks if len(c.strip()) > 20]  # Filter empty chunks
  ```

- [ ] **T4** — Create `services/orchestrator/rag/embedder.py`:
  ```python
  from sentence_transformers import SentenceTransformer
  import numpy as np

  class Embedder:
      _instance = None  # Singleton to avoid reloading model
      
      def __new__(cls):
          if cls._instance is None:
              cls._instance = super().__new__(cls)
              cls._instance.model = SentenceTransformer('nomic-ai/nomic-embed-text-v1', trust_remote_code=True)
          return cls._instance
      
      def embed(self, texts: list[str]) -> np.ndarray:
          """Returns (N, 384) float32 array."""
          return self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
      
      def embed_one(self, text: str) -> np.ndarray:
          return self.embed([text])[0]
  ```

- [ ] **T5** — Create `services/orchestrator/rag/prompts.py`:
  ```python
  SYSTEM_PROMPT_TEMPLATE = """You are GhostCopilot, an expert AI interview assistant.
  Your job is to help the candidate succeed in their technical interview.

  CANDIDATE BACKGROUND:
  {resume_summary}

  TARGET ROLE:
  {jd_summary}

  RULES:
  - Respond with 3-5 concise bullet points maximum
  - Start with the most important point
  - Use concrete, actionable language
  - For coding questions: give the algorithm approach, not full code
  - For behavioral questions: use STAR format (Situation, Task, Action, Result)
  - Never mention you are an AI
  - If you don't know, say "Consider asking for clarification"
  """

  def build_system_prompt(resume_summary: str, jd_summary: str) -> str:
      return SYSTEM_PROMPT_TEMPLATE.format(
          resume_summary=resume_summary[:2000],
          jd_summary=jd_summary[:1000]
      )
  ```

- [ ] **T6** — Create `services/orchestrator/rag/store.py` — the main interface:
  ```python
  import sqlite3, uuid, json
  from pathlib import Path
  from .chunker import chunk_text
  from .embedder import Embedder
  from .prompts import build_system_prompt

  DB_PATH = Path("./data/ghostcopilot.db")

  def _get_conn():
      DB_PATH.parent.mkdir(exist_ok=True)
      conn = sqlite3.connect(str(DB_PATH))
      conn.enable_load_extension(True)
      import sqlite_vec
      sqlite_vec.load(conn)
      conn.execute(open(Path(__file__).parent / "schema.sql").read())
      conn.commit()
      return conn

  def load_context(resume_text: str, jd_text: str) -> str:
      context_id = str(uuid.uuid4())
      embedder = Embedder()
      conn = _get_conn()
      
      conn.execute("INSERT INTO contexts (id, resume_text, jd_text) VALUES (?,?,?)",
                   (context_id, resume_text, jd_text))
      
      all_chunks = (
          [("resume", c) for c in chunk_text(resume_text)] +
          [("jd", c) for c in chunk_text(jd_text)]
      )
      
      texts = [c[1] for c in all_chunks]
      embeddings = embedder.embed(texts)
      
      for i, ((source, text), emb) in enumerate(zip(all_chunks, embeddings)):
          chunk_id = str(uuid.uuid4())
          conn.execute("INSERT INTO chunks (id, context_id, source, text, chunk_index) VALUES (?,?,?,?,?)",
                       (chunk_id, context_id, source, text, i))
          conn.execute("INSERT INTO chunk_vectors (rowid, embedding) VALUES (?, ?)",
                       (i, emb.tolist()))  # rowid-based linking
      
      conn.commit()
      conn.close()
      return context_id

  def retrieve_relevant(context_id: str, query: str, top_k: int = 3) -> list[str]:
      embedder = Embedder()
      query_vec = embedder.embed_one(query)
      conn = _get_conn()
      
      results = conn.execute("""
          SELECT c.text, distance
          FROM chunk_vectors v
          JOIN chunks c ON c.chunk_index = v.rowid
          WHERE c.context_id = ?
          AND vec_distance_cosine(v.embedding, ?) 
          ORDER BY distance LIMIT ?
      """, (context_id, query_vec.tolist(), top_k)).fetchall()
      
      conn.close()
      return [row[0] for row in results]

  def get_system_prompt(context_id: str) -> str:
      conn = _get_conn()
      row = conn.execute("SELECT resume_text, jd_text FROM contexts WHERE id=?", (context_id,)).fetchone()
      conn.close()
      if not row:
          return build_system_prompt("No resume provided.", "No job description provided.")
      resume_summary = row[0][:1500] if row[0] else "Not provided"
      jd_summary = row[1][:800] if row[1] else "Not provided"
      return build_system_prompt(resume_summary, jd_summary)
  ```

- [ ] **T7** — Create `services/orchestrator/rag/__init__.py` exporting `load_context`, `retrieve_relevant`, `get_system_prompt`.

- [ ] **T8** — Write `tests/rag/test_rag.py`:
  - Creates a test context with a sample resume and JD
  - Queries "Tell me about your Python experience"
  - Asserts retrieved chunks contain Python-related text
  - Asserts `get_system_prompt()` returns a string > 100 chars

- [ ] **T9** — Update `MODULE_STATUS.md`.

---

## Acceptance Criteria

- [ ] AC1: `load_context()` runs in < 5 seconds for a 1000-word resume + 500-word JD.
- [ ] AC2: `retrieve_relevant()` returns 3 chunks in < 50ms (after embeddings are stored).
- [ ] AC3: Retrieved chunks are semantically relevant — "Python experience" query returns Python-related text.
- [ ] AC4: The SQLite database file is created at `./data/ghostcopilot.db` and persists across restarts.
- [ ] AC5: Multiple concurrent `retrieve_relevant()` calls don't cause SQLite locking errors (use WAL mode).

---

## ⚡ Agent Handoff Prompt

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🤖 AGENT HANDOFF — GhostCopilot
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
COMPLETED MODULE : MOD-07 — RAG Context Store (SQLite)
STATUS           : [DONE / BLOCKED]

DELIVERABLES CREATED:
- services/orchestrator/rag/ (all files)
- tests/rag/test_rag.py

RETRIEVAL LATENCY: [Xms for top_k=3]
EMBEDDING LATENCY: [Xms per chunk]

NEXT MODULES UNLOCKED: MOD-08, MOD-11

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEXT AGENT INSTRUCTION:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Check MODULE_STATUS.md. Once MOD-04, MOD-05, MOD-06, MOD-07 are all DONE:

"Your assignment is MOD-08 — Central Orchestrator.
Read: AGENT_PROTOCOL.md, INTERFACES.md, modules/MOD-08_orchestrator.md"
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
