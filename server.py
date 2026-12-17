#!/usr/bin/env python3
"""Local WebSocket telemetry node backed by a SQLite event ledger."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterator

import websockets
from websockets.exceptions import ConnectionClosed

HOST = "127.0.0.1"
PORT = 8765
INITIAL_BALANCE_CENTS = 100_000
FAUCET_AMOUNT_CENTS = 10_000
POM_AMOUNT_CENTS = 25_000


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


class TelemetryNode:
    def __init__(self, database_path: str | Path = "telemetry_vault.db") -> None:
        self.database_path = Path(database_path)
        self.clients: set[Any] = set()
        self._server: Any = None
        self._initialize_database()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    @staticmethod
    def _state_hash(connection: sqlite3.Connection, balance_cents: int) -> str:
        events = [
            dict(row)
            for row in connection.execute(
                """
                SELECT id, event_type, amount_cents, balance_after_cents, created_at, payload
                FROM events ORDER BY id
                """
            )
        ]
        snapshot = {"balance_cents": balance_cents, "events": events}
        return hashlib.sha256(_canonical_json(snapshot).encode("utf-8")).hexdigest()

    def _initialize_database(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS vault_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    balance_cents INTEGER NOT NULL,
                    last_state_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL,
                    balance_after_cents INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_type_created
                    ON events(event_type, created_at);
                """
            )
            state = connection.execute(
                "SELECT balance_cents, last_state_hash FROM vault_state WHERE id = 1"
            ).fetchone()
            if state is None:
                legacy_path = self.database_path.parent / "vault_ledger.json"
                if legacy_path.exists():
                    balance_cents = self._import_legacy_ledger(connection, legacy_path)
                else:
                    balance_cents = INITIAL_BALANCE_CENTS
                    now = datetime.now(timezone.utc).isoformat()
                    connection.execute(
                        """
                        INSERT INTO events
                            (event_type, amount_cents, balance_after_cents, created_at, payload)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            "GENESIS_BLOCK",
                            INITIAL_BALANCE_CENTS,
                            INITIAL_BALANCE_CENTS,
                            now,
                            "{}",
                        ),
                    )
                state_hash = self._state_hash(connection, balance_cents)
                connection.execute(
                    "INSERT INTO vault_state (id, balance_cents, last_state_hash) VALUES (1, ?, ?)",
                    (balance_cents, state_hash),
                )
            elif self._state_hash(connection, state["balance_cents"]) != state["last_state_hash"]:
                raise RuntimeError("SQLite ledger state hash does not match its stored events")

    @staticmethod
    def _to_cents(amount: Any) -> int:
        try:
            decimal_amount = Decimal(str(amount))
        except (InvalidOperation, ValueError) as error:
            raise ValueError(f"Invalid ledger amount: {amount!r}") from error
        cents = decimal_amount * 100
        if not decimal_amount.is_finite() or cents != cents.to_integral_value():
            raise ValueError(f"Ledger amount must be a finite value with at most 2 decimals: {amount!r}")
        return int(cents)

    def _import_legacy_ledger(self, connection: sqlite3.Connection, path: Path) -> int:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Could not read legacy ledger at {path}") from error
        if not isinstance(data, dict) or not isinstance(data.get("transactions"), list):
            raise RuntimeError(
                f"Legacy ledger at {path} must contain a 'transactions' list; refusing to reset it"
            )
        if "balance" not in data:
            raise RuntimeError(f"Legacy ledger at {path} is missing its 'balance'; refusing to reset it")

        balance_cents = self._to_cents(data["balance"])
        running_balance = 0
        for transaction in data["transactions"]:
            if not isinstance(transaction, dict):
                raise RuntimeError(f"Legacy ledger at {path} contains an invalid transaction")
            event_type = transaction.get("type", transaction.get("event_type"))
            if not isinstance(event_type, str) or not event_type:
                raise RuntimeError(f"Legacy ledger at {path} contains a transaction without a type")
            if "amount" not in transaction:
                raise RuntimeError(f"Legacy transaction {event_type!r} is missing its amount")
            amount_cents = self._to_cents(transaction["amount"])
            running_balance += amount_cents
            timestamp = transaction.get("timestamp", transaction.get("created_at"))
            if not isinstance(timestamp, str) or not timestamp:
                timestamp = datetime.now(timezone.utc).isoformat()
            connection.execute(
                """
                INSERT INTO events
                    (event_type, amount_cents, balance_after_cents, created_at, payload)
                VALUES (?, ?, ?, ?, ?)
                """,
                (event_type, amount_cents, running_balance, timestamp, _canonical_json(transaction)),
            )
        if running_balance != balance_cents:
            raise RuntimeError(
                f"Legacy ledger transaction total ({running_balance / 100:.2f}) does not match "
                f"its balance ({balance_cents / 100:.2f}); refusing to reset it"
            )
        return balance_cents

    def snapshot(self) -> dict[str, Any]:
        with self._connect() as connection:
            state = connection.execute(
                "SELECT balance_cents, last_state_hash FROM vault_state WHERE id = 1"
            ).fetchone()
        if state is None:
            raise RuntimeError("Vault state is missing from the SQLite database")
        return {
            "balance": state["balance_cents"] / 100,
            "last_state_hash": state["last_state_hash"],
        }

    def _record_event(
        self, event_type: str, amount_cents: int, payload: Any = None
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            state = connection.execute(
                "SELECT balance_cents FROM vault_state WHERE id = 1"
            ).fetchone()
            if state is None:
                raise RuntimeError("Vault state is missing from the SQLite database")
            balance_cents = state["balance_cents"] + amount_cents
            cursor = connection.execute(
                """
                INSERT INTO events
                    (event_type, amount_cents, balance_after_cents, created_at, payload)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    event_type,
                    amount_cents,
                    balance_cents,
                    now,
                    _canonical_json({} if payload is None else payload),
                ),
            )
            state_hash = self._state_hash(connection, balance_cents)
            connection.execute(
                "UPDATE vault_state SET balance_cents = ?, last_state_hash = ? WHERE id = 1",
                (balance_cents, state_hash),
            )
        return {
            "type": event_type,
            "amount": amount_cents / 100,
            "balance": balance_cents / 100,
            "event_id": cursor.lastrowid,
            "last_state_hash": state_hash,
        }

    async def _broadcast(self, message: dict[str, Any]) -> None:
        encoded = _canonical_json(message)
        for client in tuple(self.clients):
            try:
                await client.send(encoded)
            except ConnectionClosed:
                self.clients.discard(client)

    async def handle(self, websocket: Any) -> None:
        self.clients.add(websocket)
        try:
            await websocket.send(_canonical_json({"type": "NODE_HANDSHAKE", **self.snapshot()}))
            async for raw_message in websocket:
                command = raw_message.strip().lower()
                if command == "ping":
                    await websocket.send(
                        _canonical_json({"type": "NET_PONG", **self.snapshot()})
                    )
                elif command == "faucet":
                    await self._broadcast(
                        self._record_event("FAUCET_MINT", FAUCET_AMOUNT_CENTS)
                    )
                elif command == "pom":
                    await self._broadcast(
                        self._record_event("POM_ATTESTATION", POM_AMOUNT_CENTS)
                    )
                else:
                    await self._handle_broadcast(websocket, raw_message)
        finally:
            self.clients.discard(websocket)

    async def _handle_broadcast(self, websocket: Any, raw_message: str) -> None:
        try:
            message = json.loads(raw_message)
        except json.JSONDecodeError:
            await websocket.send(
                _canonical_json(
                    {"type": "ERROR", "message": "Send 'ping', 'faucet', 'pom', or JSON"}
                )
            )
            return
        if not isinstance(message, dict) or message.get("type") != "BROADCAST":
            await websocket.send(
                _canonical_json({"type": "ERROR", "message": "Expected a BROADCAST JSON object"})
            )
            return
        event = self._record_event("PEER_BROADCAST", 0, message.get("payload"))
        await self._broadcast(
            {
                "type": "BROADCAST",
                "payload": message.get("payload"),
                "event_id": event["event_id"],
                "last_state_hash": event["last_state_hash"],
            }
        )

    async def start(self, host: str = HOST, port: int = PORT) -> None:
        self._server = await websockets.serve(self.handle, host, port)

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None


async def main() -> None:
    database_path = os.environ.get("TELEMETRY_DB_PATH", "telemetry_vault.db")
    node = TelemetryNode(database_path)
    await node.start()
    print(f"Telemetry node listening on ws://{HOST}:{PORT} using {database_path}")
    try:
        await asyncio.Future()
    finally:
        await node.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
