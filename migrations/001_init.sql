PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  canonical_url TEXT NOT NULL UNIQUE,
  source_type TEXT NOT NULL,
  first_seen_at TEXT NOT NULL DEFAULT (datetime('now')),
  last_seen_at TEXT NOT NULL DEFAULT (datetime('now')),
  is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS document_versions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
  http_etag TEXT,
  http_last_modified TEXT,
  content_hash TEXT NOT NULL,
  title TEXT,
  language TEXT,
  effective_date TEXT,
  expiry_date TEXT,
  is_superseded INTEGER NOT NULL DEFAULT 0,
  raw_path TEXT NOT NULL,
  parse_status TEXT NOT NULL DEFAULT 'pending'
);

CREATE INDEX IF NOT EXISTS idx_doc_versions_doc_id ON document_versions(document_id);
CREATE INDEX IF NOT EXISTS idx_doc_versions_fetched_at ON document_versions(fetched_at);

CREATE TABLE IF NOT EXISTS chunks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  document_version_id INTEGER NOT NULL REFERENCES document_versions(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL,
  content_text TEXT NOT NULL,
  content_tokens_est INTEGER NOT NULL DEFAULT 0,
  section_hint TEXT,
  page_number INTEGER
);

CREATE UNIQUE INDEX IF NOT EXISTS uidx_chunks_version_chunk_index ON chunks(document_version_id, chunk_index);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
  content_text,
  chunk_id UNINDEXED
);

CREATE TABLE IF NOT EXISTS embeddings (
  chunk_id INTEGER PRIMARY KEY REFERENCES chunks(id) ON DELETE CASCADE,
  embedding_model TEXT NOT NULL,
  embedded_at TEXT NOT NULL DEFAULT (datetime('now')),
  faiss_id INTEGER
);

CREATE INDEX IF NOT EXISTS idx_embeddings_model ON embeddings(embedding_model);

CREATE TABLE IF NOT EXISTS crawl_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT NOT NULL DEFAULT (datetime('now')),
  finished_at TEXT,
  seed_url TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'running'
);

CREATE TABLE IF NOT EXISTS crawl_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  crawl_run_id INTEGER NOT NULL REFERENCES crawl_runs(id) ON DELETE CASCADE,
  url TEXT NOT NULL,
  event_type TEXT NOT NULL,
  detail TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_crawl_events_run ON crawl_events(crawl_run_id);

CREATE TABLE IF NOT EXISTS answer_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  asked_at TEXT NOT NULL DEFAULT (datetime('now')),
  question TEXT NOT NULL,
  retrieved_chunk_ids TEXT,
  answer TEXT NOT NULL,
  model TEXT NOT NULL,
  cost_estimate REAL
);

