// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Replay only. Link the actual antt-judge dependency of each timed build.
//! The recording helper is from the engine trial at 47fa471bf.
use antt_bytes::wire::Door;

mod tape;

fn main() {
    assert!(std::env::var_os("ENGINE_REPLAY").is_some());
    let _ = tape::open();
    panic!("the replay should have exited with status 41");
}
