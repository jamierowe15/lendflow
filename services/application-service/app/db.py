"""SQLite persistence with parameterized SQL (no string-built queries -> no SQL injection).

SQLite keeps the project dependency-free to run; the repository interface is
the only place that knows about SQL, so swapping to PostgreSQL is contained.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id                    TEXT PRIMARY KEY,
    owner                 TEXT NOT NULL,
    idempotency_key       TEXT,
    status                TEXT NOT NULL,
    amount_cents          INTEGER NOT NULL CHECK (amount_cents > 0),
    term_months           INTEGER NOT NULL,
    annual_income_cents   INTEGER NOT NULL,
    monthly_debt_cents    INTEGER NOT NULL,
    date_of_birth         TEXT NOT NULL,
    postal_code           TEXT NOT NULL,
    credit_score          INTEGER,
    apr                   TEXT,
    monthly_payment_cents INTEGER,
    dti                   TEXT,
    reasons               TEXT NOT NULL DEFAULT '[]',
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL,
    UNIQUE (owner, idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_applications_status ON applications (status);

CREATE TABLE IF NOT EXISTS audit_events (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id TEXT NOT NULL REFERENCES applications (id),
    actor          TEXT NOT NULL,
    event          TEXT NOT NULL,
    detail         TEXT NOT NULL DEFAULT '{}',
    at             TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Repository:
    def __init__(self, path: str):
        self.path = path
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        d = dict(row)
        d["reasons"] = json.loads(d["reasons"])
        return d

    def create(self, app: dict[str, Any], actor: str) -> dict[str, Any]:
        now = _now()
        row = {**app, "reasons": json.dumps(app.get("reasons", [])), "created_at": now, "updated_at": now}
        cols = ", ".join(row)
        params = ", ".join(f":{k}" for k in row)  # column names are ours, values are bound
        with self._conn() as c:
            c.execute(f"INSERT INTO applications ({cols}) VALUES ({params})", row)
            self._audit(c, app["id"], actor, "CREATED", {"status": app["status"]})
        return self.get(app["id"])

    def update(self, app_id: str, actor: str, event: str, **fields: Any) -> dict[str, Any]:
        if "reasons" in fields:
            fields["reasons"] = json.dumps(fields["reasons"])
        fields["updated_at"] = _now()
        assignments = ", ".join(f"{k} = :{k}" for k in fields)
        with self._conn() as c:
            c.execute(f"UPDATE applications SET {assignments} WHERE id = :id", {**fields, "id": app_id})
            self._audit(c, app_id, actor, event, {k: v for k, v in fields.items() if k in ("status",)})
        return self.get(app_id)

    def get(self, app_id: str) -> dict[str, Any] | None:
        with self._conn() as c:
            return self._row(c.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone())

    def find_by_idempotency_key(self, owner: str, key: str) -> dict[str, Any] | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM applications WHERE owner = ? AND idempotency_key = ?",
                            (owner, key)).fetchone()
            return self._row(row)

    def list(self, *, owner: str | None = None, status: str | None = None,
             limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        clauses, params = [], []
        if owner:
            clauses.append("owner = ?")
            params.append(owner)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._conn() as c:
            rows = c.execute(f"SELECT * FROM applications {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                             (*params, limit, offset)).fetchall()
        return [self._row(r) for r in rows]

    def audit_trail(self, app_id: str) -> list[dict[str, Any]]:
        with self._conn() as c:
            rows = c.execute("SELECT actor, event, detail, at FROM audit_events WHERE application_id = ? ORDER BY id",
                             (app_id,)).fetchall()
        return [{**dict(r), "detail": json.loads(r["detail"])} for r in rows]

    @staticmethod
    def _audit(c: sqlite3.Connection, app_id: str, actor: str, event: str, detail: dict) -> None:
        c.execute("INSERT INTO audit_events (application_id, actor, event, detail, at) VALUES (?, ?, ?, ?, ?)",
                  (app_id, actor, event, json.dumps(detail), _now()))

    def ping(self) -> bool:
        with self._conn() as c:
            return c.execute("SELECT 1").fetchone()[0] == 1
