import re
import sqlite3
import threading
import time
from pathlib import Path

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages(url TEXT PRIMARY KEY, canonical TEXT, title TEXT, section TEXT, lastmod TEXT, fetched_at REAL,
  content_hash TEXT, etag TEXT, rendered INTEGER DEFAULT 0, status INTEGER);
CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, url TEXT, ord INTEGER, heading TEXT, text TEXT);
CREATE INDEX IF NOT EXISTS chunks_url ON chunks(url);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, heading, content='chunks', content_rowid='id');
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN INSERT INTO chunks_fts(rowid, text, heading) VALUES (new.id, new.text, new.heading); END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN INSERT INTO chunks_fts(chunks_fts, rowid, text, heading) VALUES ('delete', old.id, old.text, old.heading); END;
CREATE TABLE IF NOT EXISTS vectors(chunk_id INTEGER PRIMARY KEY, vec BLOB);
CREATE TABLE IF NOT EXISTS crawl_runs(id INTEGER PRIMARY KEY, started REAL, finished REAL, discovered INTEGER, fetched INTEGER,
  changed INTEGER, failed INTEGER, skipped INTEGER, note TEXT);
"""


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)  # the API serves requests from several threads
        self._lock = threading.Lock()
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self._mat = None

    def page(self, url):
        return self.db.execute("SELECT * FROM pages WHERE url=?", (url,)).fetchone()

    def save_page(self, url, meta, chunks):
        """Insert or replace a page and its chunks (old chunks and vectors are removed)."""
        d = self.db
        d.execute("DELETE FROM vectors WHERE chunk_id IN (SELECT id FROM chunks WHERE url=?)", (url,))
        d.execute("DELETE FROM chunks WHERE url=?", (url,))
        d.execute(
            "INSERT OR REPLACE INTO pages(url,canonical,title,section,lastmod,fetched_at,content_hash,etag,rendered,status) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                url,
                meta["canonical"],
                meta["title"],
                meta["section"],
                meta.get("lastmod"),
                time.time(),
                meta["hash"],
                meta.get("etag"),
                meta.get("rendered", 0),
                meta.get("status", 200),
            ),
        )
        d.executemany("INSERT INTO chunks(url,ord,heading,text) VALUES (?,?,?,?)", [(url, i, h, t) for i, (h, t) in enumerate(chunks)])
        d.commit()
        self._mat = None

    def touch(self, url, etag=None):
        self.db.execute("UPDATE pages SET fetched_at=?, etag=COALESCE(?, etag) WHERE url=?", (time.time(), etag, url))
        self.db.commit()

    def pending(self, limit):
        return self.db.execute(
            """SELECT c.id, c.heading, c.text, p.title FROM chunks c JOIN pages p USING(url)
                                  WHERE c.id NOT IN (SELECT chunk_id FROM vectors) LIMIT ?""",
            (limit,),
        ).fetchall()

    def save_vectors(self, ids, mat):
        self.db.executemany(
            "INSERT OR REPLACE INTO vectors(chunk_id, vec) VALUES (?,?)",
            [(i, v.astype(np.float32).tobytes()) for i, v in zip(ids, mat, strict=True)],
        )
        self.db.commit()
        self._mat = None

    def keyword(self, query, k=30):
        toks = re.findall(r"\w+", query)
        if not toks:
            return []
        q = " OR ".join(f'"{t}"' for t in toks)
        return [
            r["rowid"]
            for r in self.db.execute("SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts) LIMIT ?", (q, k))
        ]

    def vector(self, qvec, k=30):
        with self._lock:
            if self._mat is None:
                rows = self.db.execute("SELECT chunk_id, vec FROM vectors").fetchall()
                self._ids = [r[0] for r in rows]
                self._mat = (
                    np.vstack([np.frombuffer(r[1], dtype=np.float32) for r in rows]) if rows else np.zeros((0, len(qvec)), dtype=np.float32)
                )
        if not len(self._ids):
            return []
        sims = self._mat @ qvec
        return [self._ids[i] for i in np.argsort(-sims)[:k]]

    def chunk_rows(self, ids):
        q = ",".join("?" * len(ids))
        rows = {
            r["id"]: r
            for r in self.db.execute(
                f"SELECT c.id, c.url, c.heading, c.text, p.title FROM chunks c JOIN pages p USING(url) WHERE c.id IN ({q})", ids
            )
        }
        return [rows[i] for i in ids if i in rows]

    def version(self):
        return int(self.db.execute("SELECT COALESCE(MAX(fetched_at), 0) FROM pages").fetchone()[0])

    def stats(self):
        def one(sql):
            return self.db.execute(sql).fetchone()[0]

        return {
            "pages": one("SELECT COUNT(*) FROM pages"),
            "chunks": one("SELECT COUNT(*) FROM chunks"),
            "vectors": one("SELECT COUNT(*) FROM vectors"),
            "thin_pages": one(
                "SELECT COUNT(*) FROM pages p WHERE (SELECT COALESCE(SUM(LENGTH(text)),0) FROM chunks WHERE url=p.url) < 400"
            ),
            "rendered_pages": one("SELECT COUNT(*) FROM pages WHERE rendered=1"),
        }
