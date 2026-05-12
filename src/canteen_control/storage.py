from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class RecordStorage:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def init(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS records (
                    record_date TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.commit()

    def list_records(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT record_date, payload_json, created_at, updated_at
                FROM records
                ORDER BY record_date DESC
                """
            ).fetchall()

        records: list[dict[str, Any]] = []
        for row in rows:
            payload = json.loads(row["payload_json"])
            records.append(
                {
                    "date": row["record_date"],
                    "responsible": payload.get("responsible", ""),
                    "updated_at": row["updated_at"],
                    "created_at": row["created_at"],
                }
            )
        return records

    def load_record(self, record_date: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT payload_json
                FROM records
                WHERE record_date = ?
                """,
                (record_date,),
            ).fetchone()

        if row is None:
            return None
        return json.loads(row["payload_json"])

    def save_record(self, record_date: str, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        serialized_payload = json.dumps(payload, ensure_ascii=False)

        with self._connect() as connection:
            existing = connection.execute(
                """
                SELECT created_at
                FROM records
                WHERE record_date = ?
                """,
                (record_date,),
            ).fetchone()

            created_at = existing["created_at"] if existing is not None else now

            connection.execute(
                """
                INSERT INTO records (record_date, payload_json, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(record_date) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (record_date, serialized_payload, created_at, now),
            )
            connection.commit()

        return {
            "date": record_date,
            "created_at": created_at,
            "updated_at": now,
        }

    def delete_record(self, record_date: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                DELETE FROM records
                WHERE record_date = ?
                """,
                (record_date,),
            )
            connection.commit()
        return cursor.rowcount > 0
