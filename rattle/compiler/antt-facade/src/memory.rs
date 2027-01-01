// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! How much memory this process holds and can have, for a session of the host.

/// In bytes, with what was swapped out. It is 0 if the system does not say.
/// (in this trial it also has the profile written, if there is one)
pub fn held_memory() -> u64 {
    static ASKED: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    mark(&format!("compiler {}", ASKED.fetch_add(1, std::sync::atomic::Ordering::Relaxed)));
    antt_meter::resident_or_swapped().unwrap_or(0)
}

/// Has the image's profile written under this name.
pub(crate) fn mark(name: &str) {
    unsafe extern "Rust" {
        safe fn rattled_heap_mark(name: &str);
        safe fn rattled_heap_label(name: &str);
    }
    _ = antt_elab::TELLS.set(|name| rattled_heap_label(name));
    rattled_heap_mark(name);
}

/// A quarter of the machine's memory or, if that is less, of the least limit on a control group that this process stands in,
/// as in a container. There is no limit if the system does not say.
pub fn quarter_of_memory() -> u64 {
    // That is nine tenths of it.
    antt_meter::default_limit().map_or(u64::MAX, |most| most / 9 * 10 / 4)
}

#[cfg(all(test, any(target_os = "linux", target_os = "macos")))]
mod tests {
    use super::*;

    #[test]
    fn a_process_holds_some_memory_and_can_have_more() {
        let quarter = quarter_of_memory();
        assert_eq!(quarter, antt_meter::default_limit().unwrap() / 9 * 10 / 4);
        assert!(quarter > 0 && quarter < u64::MAX);
        // Leave room for the test process even in a small container. It can already hold more than a quarter.
        let bytes = (64 << 20).min(quarter.saturating_sub(held_memory()) / 2);
        // Without `black_box` a release build may leave out the block, which nothing reads.
        let block = std::hint::black_box(vec![1u8; bytes as usize]);
        assert!(held_memory() > bytes);
        if bytes == 64 << 20 {
            assert!(quarter > held_memory());
        }
        drop(block);
    }
}
