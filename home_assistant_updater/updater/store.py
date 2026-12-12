"""SQLite persistence. Every state transition commits before external side effects."""

import json
import sqlite3

from .policy import Settings


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        revision = self.db.execute("PRAGMA user_version").fetchone()[0]
        if revision > 1:
            raise RuntimeError("The database belongs to a newer version")
        if revision == 0:
            self.db.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS seen (
                    component TEXT NOT NULL, version TEXT NOT NULL, date TEXT NOT NULL,
                    PRIMARY KEY(component, version));
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY, uid TEXT NOT NULL UNIQUE, date TEXT NOT NULL,
                    payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS backups (
                    slug TEXT PRIMARY KEY, date TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY, date TEXT NOT NULL, level TEXT NOT NULL,
                    code TEXT NOT NULL);
                PRAGMA user_version=1;
                COMMIT;
            """)

    def close(self):
        self.db.close()

    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, **values):
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO kv VALUES (?, ?)", [
                (key, json.dumps(value, ensure_ascii=False)) for key, value in values.items()
            ])

    def settings(self):
        return Settings.model_validate(self.get("settings", {}))

    def seen(self, key, version, now):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO seen VALUES (?,?,?)", (key, version, now))
        return self.db.execute("SELECT date FROM seen WHERE component=? AND version=?", (key, version)).fetchone()[0]

    def log(self, date, level, code):
        with self.db:
            self.db.execute("INSERT INTO logs(date,level,code) VALUES (?,?,?)", (date, level, code))
            self.db.execute("DELETE FROM logs WHERE id <= (SELECT MAX(id)-3000 FROM logs)")

    def logs(self):
        return [dict(row) for row in self.db.execute("SELECT date,level,code FROM logs ORDER BY id DESC")]

    def history(self, limit=None):
        query = "SELECT payload FROM history ORDER BY id DESC"
        rows = self.db.execute(query) if limit is None else self.db.execute(query + " LIMIT ?", (limit,))
        return [json.loads(row[0]) for row in rows]

    def record(self, session, item, result):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO history(uid,date,payload) VALUES (?,?,?)", (
                f"{session['id']}:{item['key']}", result["date"], json.dumps(result, ensure_ascii=False),
            ))
            self.db.execute("INSERT OR REPLACE INTO kv VALUES ('session', ?)", (json.dumps(session),))

    def backups(self):
        return [json.loads(row[0]) for row in self.db.execute("SELECT payload FROM backups ORDER BY date DESC")]

    def save_backup(self, row):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO backups VALUES (?,?,?)", (
                row["slug"], row["date"], json.dumps(row, ensure_ascii=False),
            ))

    def counts(self):
        return self.db.execute("""
            SELECT COUNT(*) FILTER (WHERE json_extract(payload,'$.result')='updated'),
                   COUNT(*) FILTER (WHERE json_extract(payload,'$.result')='failed')
            FROM history
        """).fetchone()[:]
