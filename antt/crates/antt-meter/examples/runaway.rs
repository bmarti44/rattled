// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A throwaway. Three threads take memory as fast as they can and fill it with numbers that can't be compressed, under the
//! watch and the limit that a check of proofs has.

fn main() {
    let limit = antt_meter::default_limit_with_swap().expect("the system says");
    eprintln!("the limit is {} MiB", limit >> 20);
    let over = |held: u64| {
        eprintln!("error: it holds {} MiB of memory and swap, over nine tenths of what it can have", held >> 20);
        std::process::exit(1)
    };
    let work = |_| {
        let grow = |seed: u64| {
            let (mut it, mut kept) = (seed, Vec::new());
            loop {
                let next = |_| {
                    it ^= it << 13;
                    it ^= it >> 7;
                    it ^= it << 17;
                    it
                };
                kept.push((0..8 << 17).map(next).collect::<Vec<u64>>());
            }
        };
        std::thread::scope(|all| (1..4).for_each(|seed: u64| _ = all.spawn(move || -> () { grow(seed.wrapping_mul(0x9e37_79b9_7f4a_7c15)) })));
    };
    _ = antt_meter::run(std::thread::Builder::new(), antt_meter::resident_or_swapped, limit, over, work);
}
