"""Storage and queue contracts with local adapters for development."""
from __future__ import annotations
import json
import os
import sqlite3
from dataclasses import dataclass
from typing import Protocol

class EventStore(Protocol):
    def save(self, event_id: str, idempotency_key: str, payload: dict) -> None: ...
    def get_by_idempotency_key(self, key: str) -> dict | None: ...

class ActionQueue(Protocol):
    def publish(self, event_id: str, payload: dict) -> None: ...

class SQLiteEventStore:
    def __init__(self, path: str | None = None):
        self.path = path or os.getenv("EVENT_DB_PATH", "events.db")
        with self._connection() as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE, payload TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL)")
    def _connection(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection
    def save(self, event_id, idempotency_key, payload):
        with self._connection() as connection:
            connection.execute("INSERT INTO events VALUES (?, ?, ?, ?, datetime('now'))", (event_id, idempotency_key, json.dumps(payload), "planned"))
    def get_by_idempotency_key(self, key):
        with self._connection() as connection:
            row = connection.execute("SELECT payload FROM events WHERE idempotency_key = ?", (key,)).fetchone()
            return json.loads(row["payload"]) if row else None

class PostgresEventStore:
    """Production adapter contract. Install psycopg and provide DATABASE_URL."""
    def __init__(self, dsn: str | None = None):
        self.dsn = dsn or os.environ["DATABASE_URL"]
    def save(self, event_id, idempotency_key, payload):
        raise NotImplementedError("Implement migrations and psycopg transactions for the selected Postgres service")
    def get_by_idempotency_key(self, key):
        raise NotImplementedError("Implement the Postgres repository before enabling EVENT_STORE=postgres")

class DurableQueue:
    """Production queue contract. Implement with SQS, Pub/Sub, Kafka, or RabbitMQ."""
    def publish(self, event_id, payload):
        raise NotImplementedError("Configure a durable queue adapter before enabling QUEUE_MODE=durable")

def build_store():
    if os.getenv("EVENT_STORE", "sqlite").lower() == "postgres":
        return PostgresEventStore()
    return SQLiteEventStore()

def build_queue():
    if os.getenv("QUEUE_MODE", "local").lower() == "durable":
        return DurableQueue()
    return None
