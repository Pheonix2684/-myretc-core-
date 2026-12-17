import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import websockets

from server import TelemetryNode


class TestTelemetryNode(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.tempdir.name) / "vault.db"
        self.node = TelemetryNode(self.database_path)
        self.server = await websockets.serve(self.node.handle, "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        self.uri = f"ws://127.0.0.1:{port}"

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()
        self.tempdir.cleanup()

    async def test_handshake_and_ping(self):
        async with websockets.connect(self.uri) as ws:
            welcome = json.loads(await ws.recv())
            self.assertEqual(welcome["type"], "NODE_HANDSHAKE")
            self.assertEqual(len(welcome["last_state_hash"]), 64)

            await ws.send("ping")
            pong = json.loads(await ws.recv())
            self.assertEqual(pong["type"], "NET_PONG")

    async def test_faucet_mint_is_persisted(self):
        async with websockets.connect(self.uri) as ws:
            welcome = json.loads(await ws.recv())
            await ws.send("faucet")
            response = json.loads(await ws.recv())
            self.assertEqual(response["type"], "FAUCET_MINT")
            self.assertEqual(response["amount"], 100.00)
            self.assertEqual(response["balance"], 1100.00)
            self.assertNotEqual(response["last_state_hash"], welcome["last_state_hash"])
            with sqlite3.connect(self.database_path) as connection:
                event = connection.execute(
                    "SELECT event_type, amount_cents FROM events ORDER BY id DESC LIMIT 1"
                ).fetchone()
            self.assertEqual(event, ("FAUCET_MINT", 10_000))
        restarted_node = TelemetryNode(self.database_path)
        self.assertEqual(restarted_node.snapshot(), {
            "balance": 1100.0,
            "last_state_hash": response["last_state_hash"],
        })

    async def test_pom_attestation_is_persisted(self):
        async with websockets.connect(self.uri) as ws:
            await ws.recv()
            await ws.send("pom")
            response = json.loads(await ws.recv())
            self.assertEqual(response["type"], "POM_ATTESTATION")
            self.assertEqual(response["amount"], 250.00)
            self.assertEqual(response["balance"], 1250.00)
            with sqlite3.connect(self.database_path) as connection:
                event = connection.execute(
                    "SELECT event_type, amount_cents FROM events ORDER BY id DESC LIMIT 1"
                ).fetchone()
            self.assertEqual(event, ("POM_ATTESTATION", 25_000))

    async def test_broadcast_reaches_connected_clients(self):
        async with websockets.connect(self.uri) as sender:
            async with websockets.connect(self.uri) as receiver:
                await sender.recv()
                await receiver.recv()
                await sender.send(
                    json.dumps({"type": "BROADCAST", "payload": {"event": "ready"}})
                )
                message = json.loads(await receiver.recv())
                self.assertEqual(
                    message,
                    {
                        "type": "BROADCAST",
                        "payload": {"event": "ready"},
                        "event_id": 2,
                        "last_state_hash": self.node.snapshot()["last_state_hash"],
                    },
                )
                with sqlite3.connect(self.database_path) as connection:
                    event = connection.execute(
                        "SELECT event_type, amount_cents FROM events ORDER BY id DESC LIMIT 1"
                    ).fetchone()
                self.assertEqual(event, ("PEER_BROADCAST", 0))

    async def test_legacy_json_ledger_is_imported_without_deletion(self):
        legacy_directory = Path(self.tempdir.name) / "legacy"
        legacy_directory.mkdir()
        legacy_path = legacy_directory / "vault_ledger.json"
        legacy_path.write_text(
            json.dumps(
                {
                    "balance": 1250.00,
                    "transactions": [
                        {"type": "GENESIS_BLOCK", "amount": 1000.00},
                        {"type": "TEST_DEPOSIT", "amount": 250.00},
                    ],
                }
            ),
            encoding="utf-8",
        )
        imported = TelemetryNode(legacy_directory / "telemetry_vault.db")
        snapshot = imported.snapshot()
        self.assertEqual(snapshot["balance"], 1250.0)
        self.assertTrue(legacy_path.exists())
        with sqlite3.connect(legacy_directory / "telemetry_vault.db") as connection:
            count = connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        self.assertEqual(count, 2)
