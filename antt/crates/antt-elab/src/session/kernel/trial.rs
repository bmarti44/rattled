// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! One timing window around a compiler call. Refuse to report overlapping windows in one process.

use antt_text::door::client::trial::{self, Measuring};
use antt_tree::made::{About, Part, Role, What};
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
use std::sync::{Mutex, MutexGuard};
use std::time::Duration;

pub const KINDS: [&str; 7] = [
    "declared", "holder", "symbol", "aux", "data", "proof", "question",
];
pub type Rows = [[u64; 16]; KINDS.len()];

struct Window {
    checks: usize,
    rows: Option<Rows>,
}

static ON: AtomicBool = AtomicBool::new(false);
static WINDOW: Mutex<Window> = Mutex::new(Window {
    checks: 0,
    rows: None,
});

fn window() -> MutexGuard<'static, Window> {
    WINDOW
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
}

/// Drop on error too, so the next check starts fresh.
pub struct Check(());

impl Check {
    pub fn begin() -> Self {
        let mut w = window();
        w.rows = (w.checks == 0 && !cfg!(antt_recheck)).then_some([[0; 16]; KINDS.len()]);
        w.checks += 1;
        ON.store(w.rows.is_some(), Relaxed);
        Self(())
    }

    pub fn rows(&self) -> Option<Rows> {
        window().rows
    }
}

impl Drop for Check {
    fn drop(&mut self) {
        let mut w = window();
        w.checks -= 1;
        if w.checks == 0 {
            ON.store(false, Relaxed);
            w.rows = None;
        }
    }
}

pub(crate) fn measure() -> Option<Measuring> {
    if !ON.load(Relaxed) {
        return None;
    }
    if trial::active() {
        // Nested intervals would count the inner part twice.
        window().rows = None;
        ON.store(false, Relaxed);
        return None;
    }
    Some(Measuring::begin())
}

pub(crate) fn record(time: Measuring, part: &Part, nodes: usize, elapsed: Duration) {
    let k = match part.what {
        What::Def(Role::Declared) => 0,
        What::Def(Role::Holder | Role::HolderOfAForm) => 1,
        What::Def(Role::Symbol) => 2,
        What::Def(_) => 3,
        What::Data(..) | What::Record => 4,
        What::Question(About::Proof) => 5,
        What::Question(_) => 6,
    };
    let c = time.counts();
    let row = [
        1,
        part.bytes.len() as u64,
        nodes as u64,
        elapsed.as_nanos() as u64,
        c.decode_ns,
        c.write_ns,
        c.frames,
        c.frame_bytes,
        c.exchange_ns,
        c.extra_frames,
        c.extra_bytes,
        c.extra_ns,
        c.answer_bytes,
        c.load_ns,
        c.task_ns,
        c.attempts,
    ];
    if let Some(rows) = &mut window().rows {
        for (v, add) in rows[k].iter_mut().zip(row) {
            *v = v.saturating_add(add);
        }
    }
}
