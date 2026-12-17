#[starknet::contract]
mod LemniscateState {
    use starknet::ContractAddress;
    use starknet::get_caller_address;
    use starknet::storage::{StoragePointerReadAccess, StoragePointerWriteAccess};

    const LIMB_LIMIT: felt252 = 340282366920938463463374607431768211456;

    #[storage]
    struct Storage {
        owner: ContractAddress,
        latest_zero_point_hash_hi: felt252,
        latest_zero_point_hash_lo: felt252,
        latest_pom_attestation_hi: felt252,
        latest_pom_attestation_lo: felt252,
        has_pom_attestation: bool,
    }

    #[constructor]
    fn constructor(ref self: ContractState, owner: ContractAddress) {
        assert(!owner.is_zero(), 'OWNER_REQUIRED');
        self.owner.write(owner);
    }

    fn assert_owner(self: @ContractState) {
        assert(get_caller_address() == self.owner.read(), 'ONLY_OWNER');
    }

    fn assert_u128_limb(value: felt252) {
        assert(value < LIMB_LIMIT, 'HASH_LIMB_OUT_OF_RANGE');
    }

    #[external(v0)]
    fn commit_zero_point_hash(
        ref self: ContractState, hash_hi: felt252, hash_lo: felt252,
    ) {
        assert_owner(@self);
        assert_u128_limb(hash_hi);
        assert_u128_limb(hash_lo);
        self.latest_zero_point_hash_hi.write(hash_hi);
        self.latest_zero_point_hash_lo.write(hash_lo);
    }

    #[external(v0)]
    fn latest_zero_point_hash(self: @ContractState) -> (felt252, felt252) {
        (
            self.latest_zero_point_hash_hi.read(),
            self.latest_zero_point_hash_lo.read(),
        )
    }

    #[external(v0)]
    fn record_pom_attestation(
        ref self: ContractState, attestation_hi: felt252, attestation_lo: felt252,
    ) {
        assert_owner(@self);
        assert_u128_limb(attestation_hi);
        assert_u128_limb(attestation_lo);
        self.latest_pom_attestation_hi.write(attestation_hi);
        self.latest_pom_attestation_lo.write(attestation_lo);
        self.has_pom_attestation.write(true);
    }

    #[external(v0)]
    fn verify_pom_attestation(
        self: @ContractState, attestation_hi: felt252, attestation_lo: felt252,
    ) -> bool {
        self.has_pom_attestation.read()
            && self.latest_pom_attestation_hi.read() == attestation_hi
            && self.latest_pom_attestation_lo.read() == attestation_lo
    }
}
