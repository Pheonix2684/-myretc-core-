# -myretc-core-

Open-source Web3 telemetry engine and Cairo L2 state verification framework for
ALL Protocol (MyReTrace / MyReTC Core).

## Local telemetry node

The Python node runs on loopback at `ws://127.0.0.1:8765` and stores its ledger
in `telemetry_vault.db` (override the path with `TELEMETRY_DB_PATH`). It requires
Python 3.10+ and the `websockets` package.
If a sibling `vault_ledger.json` exists, the node imports its `balance` and
`transactions` on first database creation, validates that the transaction
amounts sum to the balance, and leaves the JSON file untouched. It refuses to
initialize a fresh ledger if that legacy file is malformed or inconsistent.

```sh
python -m pip install websockets
python server.py
```

Each connection receives a `NODE_HANDSHAKE` containing the current balance and
SHA-256 `last_state_hash`. Supported text commands are `ping`, `faucet` (+100
ReTC), and `pom` (+250 ReTC). Mint operations are local ledger events, not
transfers or independently verified token issuance. JSON clients can broadcast
an event to all connected peers with:

```json
{"type":"BROADCAST","payload":{"event":"example"}}
```

The node is bound to loopback by default; it does not provide authentication,
authorization, or a public Internet-facing endpoint. Do not expose it directly
to an untrusted network.

## Tests

Install pytest and run the integration tests with:

```sh
python -m pip install pytest
python -m pytest -q
```

Tests use a temporary SQLite database and an ephemeral loopback port.

## Cairo interface

`contracts/lemniscate_state.cairo` is a preliminary Starknet contract. Its
owner-gated write functions store the most recent state hash and PoM attestation
as two 128-bit limbs, preserving the full 256-bit SHA-256 digest. The verification
view checks whether a digest matches the most recently owner-recorded
attestation; it does **not** validate a cryptographic proof or signature. Compile
and test with a Cairo 2.0 / Scarb toolchain before deployment. No testnet
deployment or grant submission has been performed.

To pass a 64-character hexadecimal digest to the contract, interpret it as an
unsigned 256-bit integer; `hash_hi` is the upper 128 bits and `hash_lo` is the
lower 128 bits.
