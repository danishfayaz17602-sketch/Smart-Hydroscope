"""Optional PostGIS-backed analysis history using PostgreSQL JSONB."""
from __future__ import annotations

import os
from typing import Any

import psycopg
from psycopg.types.json import Jsonb


class PersistenceUnavailable(RuntimeError):
    """Raised when the configured analysis store is unavailable."""


def _database_url() -> str:
    value = os.getenv("DATABASE_URL", "").strip()
    if not value:
        raise PersistenceUnavailable("Analysis history is not configured; set DATABASE_URL to enable PostGIS persistence")
    return value


def _connect() -> psycopg.Connection:
    try:
        connection = psycopg.connect(_database_url(), connect_timeout=5)
        with connection.cursor() as cursor:
            cursor.execute("CREATE EXTENSION IF NOT EXISTS postgis")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS analysis_runs (
                    id BIGSERIAL PRIMARY KEY,
                    analysis_type VARCHAR(40) NOT NULL,
                    payload JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS analysis_runs_created_at_idx
                ON analysis_runs (created_at DESC)
            """)
        connection.commit()
        return connection
    except PersistenceUnavailable:
        raise
    except psycopg.Error as exc:
        raise PersistenceUnavailable(f"PostGIS analysis store is unavailable: {exc}") from exc


def save_analysis(analysis_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Persist one bounded analysis snapshot and return its database identifier."""
    try:
        with _connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "INSERT INTO analysis_runs (analysis_type, payload) VALUES (%s, %s) RETURNING id, created_at",
                    (analysis_type, Jsonb(payload)),
                )
                row = cursor.fetchone()
                return {"id": row[0], "analysis_type": analysis_type, "created_at": row[1].isoformat()}
    except PersistenceUnavailable:
        raise
    except psycopg.Error as exc:
        raise PersistenceUnavailable(f"Could not save analysis: {exc}") from exc


def list_analyses(limit: int = 20) -> list[dict[str, Any]]:
    """Return the newest saved analysis snapshots."""
    try:
        with _connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, analysis_type, payload, created_at FROM analysis_runs ORDER BY created_at DESC LIMIT %s",
                    (limit,),
                )
                rows = cursor.fetchall()
                return [
                    {"id": row[0], "analysis_type": row[1], "payload": row[2], "created_at": row[3].isoformat()}
                    for row in rows
                ]
    except PersistenceUnavailable:
        raise
    except psycopg.Error as exc:
        raise PersistenceUnavailable(f"Could not read analysis history: {exc}") from exc
