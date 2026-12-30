// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Wall time and traffic during a single synchronous part. This data stays outside the wire.

use std::cell::Cell;
use std::time::Instant;

#[derive(Clone, Copy, Default)]
pub struct Counts {
    pub decode_ns: u64,
    pub write_ns: u64,
    pub frames: u64,
    pub frame_bytes: u64,
    pub exchange_ns: u64,
    pub extra_frames: u64,
    pub extra_bytes: u64,
    pub extra_ns: u64,
    pub answer_bytes: u64,
    pub load_ns: u64,
    pub task_ns: u64,
    pub attempts: u64,
}

thread_local! {
    static CURRENT: Cell<Option<Counts>> = const { Cell::new(None) };
}

/// A worker can begin another part after a panic. Restore its previous counters on every exit.
pub struct Measuring(Option<Counts>);

impl Measuring {
    pub fn begin() -> Self {
        Self(CURRENT.replace(Some(Counts::default())))
    }

    pub fn counts(&self) -> Counts {
        CURRENT.get().unwrap_or_default()
    }
}

impl Drop for Measuring {
    fn drop(&mut self) {
        CURRENT.set(self.0);
    }
}

pub fn active() -> bool {
    CURRENT.get().is_some()
}

fn record(add: impl FnOnce(&mut Counts)) {
    if let Some(mut counts) = CURRENT.get() {
        add(&mut counts);
        CURRENT.set(Some(counts));
    }
}

pub fn judge([loading, checking, attempts]: [u64; 3]) {
    record(|c| {
        c.load_ns = c.load_ns.saturating_add(loading);
        c.task_ns = c.task_ns.saturating_add(checking);
        c.attempts = c.attempts.saturating_add(attempts);
    });
}

pub(in crate::door) struct Reading(Option<Instant>);

impl Reading {
    pub(in crate::door) fn begin() -> Self {
        Self(active().then(Instant::now))
    }
}

impl Drop for Reading {
    fn drop(&mut self) {
        if let Some(start) = self.0 {
            let ns = start.elapsed().as_nanos() as u64;
            record(|c| c.decode_ns = c.decode_ns.saturating_add(ns));
        }
    }
}

pub(super) fn written(start: Instant) {
    let ns = start.elapsed().as_nanos() as u64;
    record(|c| c.write_ns = c.write_ns.saturating_add(ns));
}

pub(super) fn exchanged(start: Instant, checks: bool, sent: usize, answer: usize) {
    let ns = start.elapsed().as_nanos() as u64;
    record(|c| {
        if checks {
            c.frames = c.frames.saturating_add(1);
            c.frame_bytes = c.frame_bytes.saturating_add(sent as u64);
            c.exchange_ns = c.exchange_ns.saturating_add(ns);
        } else {
            c.extra_frames = c.extra_frames.saturating_add(1);
            c.extra_bytes = c.extra_bytes.saturating_add(sent as u64);
            c.extra_ns = c.extra_ns.saturating_add(ns);
        }
        c.answer_bytes = c.answer_bytes.saturating_add(answer as u64);
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn counters_stay_in_their_part_and_thread() {
        let first = Measuring::begin();
        exchanged(Instant::now(), true, 100, 20);
        {
            let second = Measuring::begin();
            std::thread::spawn(|| assert!(!active())).join().unwrap();
            exchanged(Instant::now(), false, 23, 4);
            assert_eq!(second.counts().extra_bytes, 23);
            assert_eq!(second.counts().frames, 0);
        }
        judge([15, 35, 1]);
        let c = first.counts();
        assert_eq!(
            (c.frame_bytes, c.answer_bytes, c.extra_frames),
            (100, 20, 0)
        );
        assert_eq!((c.load_ns, c.task_ns, c.attempts), (15, 35, 1));
        drop(first);
        assert!(!active());
    }
}
