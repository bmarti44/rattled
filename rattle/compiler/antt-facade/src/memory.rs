// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! How much memory this process holds and can have, for a session of the host.

/// In bytes, with what was swapped out. It is 0 if the system does not say.
pub fn held_memory() -> u64 {
    antt_meter::resident_or_swapped().unwrap_or(0)
}

/// A quarter of the machine's memory or, if that is less, of the least limit on a control group that this process stands in,
/// as in a container. There is no limit if the system does not say.
pub fn quarter_of_memory() -> u64 {
    // That is nine tenths of it.
    antt_meter::default_limit().map_or(u64::MAX, |most| most / 9 * 10 / 4)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_process_holds_some_memory_and_can_have_more() {
        // Without `black_box` a release build may leave out the block, which nothing reads.
        let block = std::hint::black_box(vec![1u8; 64 << 20]);
        assert!(held_memory() > 64 << 20);
        assert!(quarter_of_memory() > held_memory());
        assert!(quarter_of_memory() < u64::MAX);
        drop(block);
    }
}
