// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: a panic, a full memory, a refused thread or two different answers end the process with an
// error, and a check that is under way can be watched.

//! Runs antt on threads that have a large stack. Those of its parser stay until a check begins, since starting
//! one costs more than parsing most texts does.
//!
//! What cuts antt off ends the process at once, with an error that names the step and the crate. No
//! caller in Rattle could catch a panic, and a step writes its output only after its last check.

use std::io::Write;
use std::panic::AssertUnwindSafe;
use std::panic::catch_unwind;
use std::sync::Arc;
use std::sync::Condvar;
use std::sync::Mutex;
use std::sync::MutexGuard;
use std::sync::PoisonError;
use std::sync::atomic::AtomicUsize;
use std::sync::atomic::Ordering;
use std::sync::mpsc::Sender;
use std::sync::mpsc::channel;
use std::thread::Builder;
use std::thread::JoinHandle;

use antt_terms::STACK_BYTES;
use antt_terms::StackBudget;

type Job = Box<dyn FnOnce(StackBudget) + Send>;

struct Parser {
    jobs: Sender<Job>,
    thread: JoinHandle<()>,
}

/// Each stack takes 1 GiB of address space, which `ulimit -v` counts.
const MOST_PARSERS: usize = 4;

/// A caller holds one while its job runs, so a job mustn't call `on_large_stack` or begin a check.
static PARSERS: [Mutex<Option<Parser>>; MOST_PARSERS] = [const { Mutex::new(None) }; MOST_PARSERS];

/// What helps a check that holds too much. macOS makes swap by itself, as far as the disk has room.
const MORE: &str =
    if cfg!(target_os = "macos") { "memory or free disk space (macOS makes swap there)" } else { "memory or swap" };

/// Runs a check, and ends the process if that comes to hold nine tenths of the memory and swap that it can have.
/// The system might kill something else.
pub(crate) fn watched<T: Send + 'static>(work: impl FnOnce(StackBudget) -> T + Send + 'static) -> T {
    let limit = antt_meter::default_limit_with_swap().unwrap_or(u64::MAX);
    held_to(limit, work)
}

/// Watches this process from a thread beside, for a check that is under way already.
pub(crate) fn watch_from_beside() {
    let limit = antt_meter::default_limit_with_swap().unwrap_or(u64::MAX);
    let look = move || {
        while let Some(held) = antt_meter::resident_or_swapped() {
            if held > limit {
                over(held);
            }
            std::thread::sleep(antt_meter::rest(held, limit));
        }
    };
    if let Err(why) = Builder::new().spawn(look) {
        end_without_thread(&why);
    }
}

/// The process ends here.
fn over(held: u64) {
    let held = held as f64 / (1u64 << 30) as f64;
    end(&format!(
        "{} holds {held:.1} GiB of memory and swap, over nine tenths of what it can have; give it more \
         {MORE}, or fewer `--threads` (in Bazel, `large = True` does that for a theorem), or split a proof \
         that computes much",
        this_step()
    ))
}

fn held_to<T: Send + 'static>(limit: u64, work: impl FnOnce(StackBudget) -> T + Send + 'static) -> T {
    let on_thread = |_| work(StackBudget::at_thread_entry(STACK_BYTES));
    let thread = Builder::new().stack_size(STACK_BYTES);
    #[cfg(all(test, target_os = "macos"))]
    let thread = tests::stack_in_child(thread);
    match antt_meter::run(thread, antt_meter::resident_or_swapped, limit, over, on_thread) {
        Ok(outcome) => outcome.unwrap_or_else(|_| end_at_fault()),
        Err(why) => end_without_thread(&why),
    }
}

/// Rust has said what the panic was, and where.
fn end_at_fault() -> ! {
    end(&format!(
        "a fault of the compiler, in AnTT or in how it is called, ended {}; please report it with the lines above \
         and the input",
        this_step()
    ))
}

fn end_without_thread(why: &std::io::Error) -> ! {
    end(&format!(
        "{} can't start a thread with 1 GiB of address space for its stack: {why}; raise the limit on that \
         (`ulimit -v`, `ulimit -d`) or on threads (`ulimit -u`)",
        this_step()
    ))
}

pub(crate) fn end(message: &str) -> ! {
    // Nobody is left to tell if this fails.
    _ = writeln!(std::io::stderr(), "error: {message}");
    antt_process_sys::exit_now(1)
}

/// By the command line, which Rust's own library may not have in a program that starts without it.
fn this_step() -> String {
    let line = std::fs::read("/proc/self/cmdline").unwrap_or_default();
    let words = Vec::from_iter(line.split(|&it| it == 0).map(String::from_utf8_lossy));
    let name = words.iter().skip_while(|it| *it != "--crate-name").nth(1);
    match (words.get(1), name) {
        (Some(step), Some(name)) => format!("the {step} step of the crate `{name}`"),
        _ => "this check".to_string(),
    }
}

/// Like `antt_terms::with_large_stack`.
pub(crate) fn on_large_stack<T: Send + 'static>(
    work: impl FnOnce(StackBudget) -> T + Send + 'static,
) -> T {
    let mut held = hold_one();
    if held.is_none() {
        *held = start();
    }
    let Some(parser) = &*held else {
        drop(held);
        return antt_terms::try_with_large_stack(work).unwrap_or_else(|why| end_without_thread(&why));
    };

    let reply = Arc::new((Mutex::new(None), Condvar::new()));
    let theirs = reply.clone();
    let job = move |stack| {
        *lock(&theirs.0) = Some(catch_unwind(AssertUnwindSafe(|| work(stack))));
        theirs.1.notify_one();
    };
    let sent = parser.jobs.send(Box::new(job));
    sent.expect("a parser runs until its sender is dropped");

    let mut slot = lock(&reply.0);
    let outcome = loop {
        match slot.take() {
            Some(outcome) => break outcome,
            None => slot = reply.1.wait(slot).unwrap_or_else(PoisonError::into_inner),
        }
    };
    drop(held);
    outcome.unwrap_or_else(|_| end_at_fault())
}

/// Waits for running jobs, then ends the threads to give back their address space.
pub(crate) fn end_parsers() {
    for parser in &PARSERS {
        if let Some(Parser { jobs, thread }) = lock(parser).take() {
            drop(jobs);
            _ = thread.join();
        }
    }
}

/// The first that is free. If none is, waiting callers are spread evenly among them.
fn hold_one() -> MutexGuard<'static, Option<Parser>> {
    static TURN: AtomicUsize = AtomicUsize::new(0);
    let free = PARSERS.iter().find_map(|it| it.try_lock().ok());
    free.unwrap_or_else(|| lock(&PARSERS[TURN.fetch_add(1, Ordering::Relaxed) % MOST_PARSERS]))
}

/// The system may refuse the thread.
fn start() -> Option<Parser> {
    let (jobs, queue) = channel::<Job>();
    let run = move || {
        let stack = StackBudget::at_thread_entry(STACK_BYTES);
        queue.into_iter().for_each(|job| job(stack));
    };
    let thread = Builder::new().stack_size(STACK_BYTES).spawn(run).ok()?;
    Some(Parser { jobs, thread })
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

#[cfg(test)]
mod tests {
    use super::*;

    const NO_THREAD: &str = "a_check_that_gets_no_thread_is_an_error";

    // macOS refuses `ulimit -v`. Ask it for a stack larger than its address space in this one child.
    // Thread creation itself has to fail, just as under the limit on Linux.
    #[cfg(target_os = "macos")]
    pub(super) fn stack_in_child(thread: Builder) -> Builder {
        if std::env::var("ENDS").as_deref() == Ok(NO_THREAD) {
            thread.stack_size(1usize << 56)
        } else {
            thread
        }
    }

    /// Runs `ends` in a process of its own, which is this file's `test` once more, under a shell's `limit`. It has to
    /// end with an error. Gives what it wrote to standard error.
    fn errors_of(test: &str, limit: &str, ends: impl FnOnce()) -> String {
        if std::env::var_os("ENDS").is_some() {
            ends();
            std::process::exit(0);
        }
        let own = std::env::current_exe().unwrap();
        let mut command = std::process::Command::new("bash");
        command.args(["-c", &format!("{limit} exec \"$@\""), "bash"]).arg(own);
        command.args(["--exact", "--nocapture", "--test-threads=1", &format!("stacks::tests::{test}")]);
        let done = command.env("ENDS", test).output().unwrap();
        let errors = String::from_utf8(done.stderr).unwrap();
        assert_eq!(done.status.code(), Some(1), "{errors}");
        errors
    }

    #[test]
    fn a_panic_in_a_check_is_an_error() {
        let errors = errors_of("a_panic_in_a_check_is_an_error", "", || watched(|_| panic!("it broke")));
        assert!(errors.contains("it broke"), "{errors}");
        assert!(errors.contains("\nerror: a fault of the compiler"), "{errors}");
    }

    #[test]
    fn a_panic_in_a_parser_is_an_error() {
        let errors = errors_of("a_panic_in_a_parser_is_an_error", "", || on_large_stack(|_| panic!("it broke")));
        assert!(errors.contains("\nerror: a fault of the compiler"), "{errors}");
    }

    #[test]
    fn a_check_that_holds_too_much_is_ended() {
        let errors = errors_of("a_check_that_holds_too_much_is_ended", "", || {
            let own = antt_meter::resident_or_swapped().unwrap();
            held_to(own + (64 << 20), |_| {
                let _held = std::hint::black_box(vec![1u8; 256 << 20]);
                std::thread::sleep(std::time::Duration::from_secs(60));
            });
        });
        assert!(errors.contains("error: this check holds 0."), "{errors}");
        let more = if cfg!(target_os = "macos") { "memory or free disk space (" } else { "memory or swap, or fewer " };
        assert!(errors.contains(&format!("; give it more {more}")), "{errors}");
    }

    #[test]
    fn a_check_that_gets_no_thread_is_an_error() {
        let limit = if cfg!(target_os = "macos") { "" } else { "ulimit -v 1000000;" };
        let errors = errors_of(NO_THREAD, limit, || watched(|_| ()));
        assert!(errors.contains("error: this check can't start a thread"), "{errors}");
    }
}
