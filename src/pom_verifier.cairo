#[starknet::interface]
pub trait IPomVerifier<TContractState> {
    fn verify_and_mint(ref self: TContractState, state_hash: felt252, uptime_seconds: u64);
    fn get_total_minted(self: @TContractState) -> u256;
    fn get_node_status(self: @TContractState, node_address: starknet::ContractAddress) -> felt252;
}

#[starknet::contract]
pub mod PomVerifier {
    use starknet::get_caller_address;
    use starknet::ContractAddress;
    use core::num::traits::Zero;

    #[storage]
    struct Storage {
        total_minted: u256,
        treasury_balance: u256,
        node_states: LegacyMap::<ContractAddress, felt252>,
        node_uptime: LegacyMap::<ContractAddress, u64>,
    }

    #[event]
    #[derive(Drop, starknet::Event)]
    pub enum Event {
        TokensMinted: TokensMinted,
        TreasurySplit: TreasurySplit,
    }

    #[derive(Drop, starknet::Event)]
    pub struct TokensMinted {
        pub node: ContractAddress,
        pub amount: u256,
        pub state_hash: felt252,
    }

    #[derive(Drop, starknet::Event)]
    pub struct TreasurySplit {
        pub amount: u256,
    }

    #[constructor]
    fn constructor(ref self: ContractState) {
        self.total_minted.write(0);
        self.treasury_balance.write(0);
    }

    #[abi(embed_v0)]
    impl PomVerifierImpl of super::IPomVerifier<ContractState> {
        fn verify_and_mint(ref self: ContractState, state_hash: felt252, uptime_seconds: u64) {
            let caller = get_caller_address();
            assert(!caller.is_zero(), 'Invalid caller address');
            assert(uptime_seconds >= 60, 'Insufficient node uptime');

            let reward: u256 = 250000000000000000000;
            let treasury_share: u256 = reward * 20 / 100;
            let node_share: u256 = reward - treasury_share;

            self.node_states.write(caller, state_hash);
            let prev_uptime = self.node_uptime.read(caller);
            self.node_uptime.write(caller, prev_uptime + uptime_seconds);

            let current_total = self.total_minted.read();
            self.total_minted.write(current_total + reward);

            let current_treasury = self.treasury_balance.read();
            self.treasury_balance.write(current_treasury + treasury_share);

            self.emit(TokensMinted { node: caller, amount: node_share, state_hash: state_hash });
            self.emit(TreasurySplit { amount: treasury_share });
        }

        fn get_total_minted(self: @ContractState) -> u256 {
            self.total_minted.read()
        }

        fn get_node_status(self: @ContractState, node_address: ContractAddress) -> felt252 {
            self.node_states.read(node_address)
        }
    }
}
