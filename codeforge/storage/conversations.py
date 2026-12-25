"""Transactional SQLite conversation storage with session isolation."""
from contextlib import contextmanager
import json
import sqlite3
from datetime import datetime, timezone

class ConversationStore:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, session TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL, sources TEXT NOT NULL, created TEXT NOT NULL)")
            conn.execute("CREATE INDEX IF NOT EXISTS session_turns ON turns(session, id)")

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def history(self, session, limit=50):
        with self.connect() as conn:
            rows = conn.execute("SELECT question, answer, sources FROM turns WHERE session=? ORDER BY id DESC LIMIT ?", (session, limit)).fetchall()
        return [{"question": q, "answer": a, "sources": json.loads(s)} for q,a,s in reversed(rows)]

    def append(self, session, question, answer, sources):
        with self.connect() as conn:
            conn.execute("INSERT INTO turns(session,question,answer,sources,created) VALUES(?,?,?,?,?)", (session,question,answer,json.dumps(sources),datetime.now(timezone.utc).isoformat()))

    def clear(self, session):
        with self.connect() as conn:
            conn.execute("DELETE FROM turns WHERE session=?", (session,))

def bounded_history(turns, budget):
    selected = []
    for turn in reversed(turns):
        text = f"User: {turn['question']}\nTutor: {turn['answer']}\n"
        if len(text) > budget:
            break
        selected.append(text)
        budget -= len(text)
    return "".join(reversed(selected))
