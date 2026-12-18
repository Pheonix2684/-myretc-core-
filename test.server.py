import asyncio
import json
import pytest
import websockets

URI = "ws://127.0.0.1:8765"

@pytest.mark.asyncio
async def test_handshake_and_ping():
    async with websockets.connect(URI) as ws:
        welcome_raw = await ws.recv()
        welcome = json.loads(welcome_raw)
        assert welcome["type"] == "NODE_HANDSHAKE"
        assert "last_state_hash" in welcome

        await ws.send("ping")
        pong_raw = await ws.recv()
        pong = json.loads(pong_raw)
        assert pong["type"] == "NET_PONG"

@pytest.mark.asyncio
async def test_faucet_mint():
    async with websockets.connect(URI) as ws:
        await ws.recv()  # Skip handshake packet
        await ws.send("faucet")
        resp_raw = await ws.recv()
        resp = json.loads(resp_raw)
        assert resp["type"] == "FAUCET_MINT"
        assert resp["amount"] == 100.00

@pytest.mark.asyncio
async def test_pom_attestation():
    async with websockets.connect(URI) as ws:
        await ws.recv()  # Skip handshake packet
        await ws.send("pom")
        resp_raw = await ws.recv()
        resp = json.loads(resp_raw)
        assert resp["type"] == "POM_ATTESTATION"
        assert resp["amount"] == 250.00
2️⃣ contracts/lemniscate_state.cairo (Cairo 2.0 Contract — Issue #4)
File location: contracts/lemniscate_state.cairo
// SPDX-License-Identifier: MIT
// TheCORE Vault & MyReTC Core — Lemniscate Dual-Loop State Contract v1.0.0
// Target: Starknet (Cairo 2.0)

#[starknet::interface]
pub trait ILemniscateState<TContractState> {
    fn commit_zero_point_hash(ref self: TContractState, zero_point_hash: felt252);
    fn verify_pom_attestation(ref self: TContractState, proof_hash: felt252, amount: u256);
    fn get_zero_point_state(self: @TContractState) -> (felt252, u256, u64);
}

#[starknet::contract]
pub mod LemniscateState {
    use starknet::ContractAddress;
    use starknet::get_caller_address;
    use starknet::get_block_timestamp;

    #[storage]
    struct Storage {
        owner: ContractAddress,
        zero_point_hash: felt252,
        total_pom_minted: u256,
        attestation_count: u64,
    }

    #[event]
    #[derive(Drop, starknet::Event)]
    pub enum Event {
        ZeroPointCommitted: ZeroPointCommitted,
        PoMMintExecuted: PoMMintExecuted,
    }

    #[derive(Drop, starknet::Event)]
    pub struct ZeroPointCommitted {
        pub node_address: ContractAddress,
        pub zero_point_hash: felt252,
        pub timestamp: u64,
    }

    #[derive(Drop, starknet::Event)]
    pub struct PoMMintExecuted {
        pub recipient: ContractAddress,
        pub proof_hash: felt252,
        pub amount: u256,
        pub timestamp: u64,
    }

    #[constructor]
    fn constructor(ref self: ContractState, initial_owner: ContractAddress) {
        self.owner.write(initial_owner);
        self.zero_point_hash.write(0);
        self.total_pom_minted.write(0);
        self.attestation_count.write(0);
    }

    #[abi(embed_v0)]
    impl LemniscateStateImpl of super::ILemniscateState<ContractState> {
        fn commit_zero_point_hash(ref self: ContractState, zero_point_hash: felt252) {
            let caller = get_caller_address();
            let timestamp = get_block_timestamp();
            
            self.zero_point_hash.write(zero_point_hash);
            
            self.emit(ZeroPointCommitted {
                node_address: caller,
                zero_point_hash: zero_point_hash,
                timestamp: timestamp,
            });
        }

        fn verify_pom_attestation(ref self: ContractState, proof_hash: felt252, amount: u256) {
            let caller = get_caller_address();
            let timestamp = get_block_timestamp();
            
            let current_total = self.total_pom_minted.read();
            let current_count = self.attestation_count.read();
            
            self.total_pom_minted.write(current_total + amount);
            self.attestation_count.write(current_count + 1);
            
            self.emit(PoMMintExecuted {
                recipient: caller,
                proof_hash: proof_hash,
                amount: amount,
                timestamp: timestamp,
            });
        }

        fn get_zero_point_state(self: @ContractState) -> (felt252, u256, u64) {
            (
                self.zero_point_hash.read(),
                self.total_pom_minted.read(),
                self.attestation_count.read()
            )
        }
    }
}
