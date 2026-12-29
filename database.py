"""SQLite locally, PostgreSQL when DATABASE_URL is set."""

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
DATABASE = os.getenv("RESUME_DATABASE") or str(ROOT / "resumeai_pro.db")
POSTGRES = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
DatabaseError = sqlite3.Error
IntegrityError = sqlite3.IntegrityError
if POSTGRES:
    import psycopg
    from psycopg.rows import dict_row
    DatabaseError = psycopg.Error
    IntegrityError = psycopg.IntegrityError


class PostgresConnection:
    """Use the existing parameterized SQL and keep timestamps compatible with templates."""

    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=()):
        sql = sql.replace("?", "%s").replace("DATE('now')", "CURRENT_DATE")
        if isinstance(params, dict):
            sql = re.sub(r":(\w+)", r"%(\1)s", sql)
        return self.conn.execute(sql, params)

FREE_DAILY_LIMIT = 3
LIST_FIELDS = ("skills_found", "skills_missing", "strengths", "improvements", "quick_wins", "keywords")


@contextmanager
def connect():
    if POSTGRES:
        with psycopg.connect(POSTGRES, row_factory=dict_row, connect_timeout=10,
                             prepare_threshold=None) as conn:
            conn.execute("SET LOCAL TIME ZONE 'UTC'")
            yield PostgresConnection(conn)
        return
    if os.getenv("VERCEL"):
        raise RuntimeError("Set DATABASE_URL to a PostgreSQL connection string on Vercel.")
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    schema = (ROOT / "schema.sql").read_text(encoding="utf-8")
    with connect() as db:
        if POSTGRES:
            db.execute("SELECT pg_advisory_xact_lock(2846501)")
            schema = schema.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
        else:
            db.executescript(schema)


def as_dict(row):
    result = dict(row)
    if POSTGRES:
        for key in ("created_at", "paid_at"):
            if result.get(key):
                result[key] = str(result[key])
    return result


def one(query, params=()):
    with connect() as db:
        row = db.execute(query, params).fetchone()
        return as_dict(row) if row else None


def rows(query, params=()):
    with connect() as db:
        return [as_dict(row) for row in db.execute(query, params)]


def today_count(db, user_id):
    return db.execute("""
        SELECT COUNT(*) AS total FROM analyses WHERE user_id=? AND created_at >= DATE('now')
    """, (user_id,)).fetchone()["total"]


def reports(user_id, limit=-1):
    return rows("""
        SELECT id, filename, overall_score, created_at, summary FROM analyses
        WHERE user_id=? ORDER BY id DESC LIMIT ?
    """, (user_id, None if POSTGRES and limit == -1 else limit))


def purchases(user_id):
    return rows("""
        SELECT amount, currency, payment_id, paid_at FROM payment_orders
        WHERE user_id=? AND status='paid' ORDER BY paid_at DESC
    """, (user_id,))


def report(user_id, report_id):
    data = one("SELECT * FROM analyses WHERE id=? AND user_id=?", (report_id, user_id))
    if data:
        for field in LIST_FIELDS:
            data[field] = json.loads(data[field] or "[]")
        # Legacy reports stored a plain list. Keep that API field stable.
        if isinstance(data["keywords"], dict):
            data["review"] = data["keywords"]["review"]
            data["keywords"] = data["keywords"]["terms"]
    return data


def save_report(user, data):
    # Recheck inside the write lock if two tabs submitted at once.
    with connect() as db:
        if POSTGRES:
            db.execute("SELECT id FROM users WHERE id=? FOR UPDATE", (user["id"],))
        else:
            db.execute("BEGIN IMMEDIATE")
        if user["plan"] != "pro" and today_count(db, user["id"]) >= FREE_DAILY_LIMIT:
            return None
        record = dict(data, user_id=user["id"])
        for field in LIST_FIELDS:
            record[field] = json.dumps(data[field])
        if "review" in data:
            record["keywords"] = json.dumps({"terms": data["keywords"], "review": data["review"]})
        cursor = db.execute("""
            INSERT INTO analyses (
                user_id, filename, overall_score, ats_score, skills_score, experience_score,
                content_score, skills_found, skills_missing, strengths, improvements,
                quick_wins, keywords, summary, job_fit_reason
            ) VALUES (
                :user_id, :filename, :overall_score, :ats_score, :skills_score, :experience_score,
                :content_score, :skills_found, :skills_missing, :strengths, :improvements,
                :quick_wins, :keywords, :summary, :job_fit_reason
            )
            RETURNING id
        """, record)
        return cursor.fetchone()["id"]
