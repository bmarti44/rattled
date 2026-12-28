// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Two threads, of which one asks and the other answers. While the first one waits, the second may copy the process
//! ([`Desk::copy`]), if the process has no other thread but those that its host has named.
//!
//! A copy has only the thread that made it. A lock that another thread held stays held there forever, also one of the allocator
//! or of std. So the thread that asks does its last allocation and gives back its last lock before it says that there is a question.
//! From then on it does nothing but look at a flag and sleep.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, MutexGuard, OnceLock, PoisonError};
use std::thread::Thread;
use std::time::{Duration, Instant};

pub struct Desk<Q, A> {
    question: Mutex<Option<Q>>,
    answer: Mutex<Option<A>>,
    /// Who asked last.
    asker: Mutex<Option<Thread>>,
    answerer: OnceLock<Thread>,
    /// Set as the last thing before the asker only sleeps, and taken back by the answer.
    is_asked: AtomicBool,
    is_answered: AtomicBool,
    is_closed: AtomicBool,
    asleep: usize,
}

/// How long a copy waits for threads that are about to end.
const A_WHILE: Duration = Duration::from_secs(2);

impl<Q, A> Desk<Q, A> {
    /// `asleep`: how many other threads the process always has. The caller promises of each that it only waits for one of the two
    /// to end, or that it shares no lock with what a copy does, the allocator's among them.
    pub fn new(asleep: usize) -> Desk<Q, A> {
        Desk {
            question: Mutex::new(None),
            answer: Mutex::new(None),
            asker: Mutex::new(None),
            answerer: OnceLock::new(),
            is_asked: AtomicBool::new(false),
            is_answered: AtomicBool::new(false),
            is_closed: AtomicBool::new(false),
            asleep,
        }
    }

    /// Waits for the answer. The question comes back if nobody answers any more. One thread at a time may ask.
    ///
    /// # Errors
    ///
    /// The question, if the other thread has closed the desk.
    pub fn ask(&self, question: Q) -> Result<A, Option<Q>> {
        *lock(&self.asker) = Some(std::thread::current());
        *lock(&self.question) = Some(question);
        // (a handle of its own, so that nothing is given back between the flag and the sleep)
        let answerer = self.answerer.wait().clone();
        self.is_asked.store(true, Ordering::SeqCst);
        // From here on to the end of the loop: no allocation and no lock. On Linux both calls are an atomic and a system call.
        answerer.unpark();
        while !self.is_answered.load(Ordering::SeqCst) && !self.is_closed.load(Ordering::SeqCst) {
            std::thread::park();
        }
        self.is_answered.store(false, Ordering::SeqCst);
        match lock(&self.answer).take() {
            Some(answer) => Ok(answer),
            None => Err(lock(&self.question).take()),
        }
    }

    /// The next question. The thread that calls this first is the one that answers from then on.
    pub fn next(&self) -> Q {
        self.answerer.get_or_init(std::thread::current);
        loop {
            if self.is_asked.load(Ordering::SeqCst)
                && let Some(question) = lock(&self.question).take()
            {
                return question;
            }
            std::thread::park();
        }
    }

    pub fn answer(&self, answer: A) {
        *lock(&self.answer) = Some(answer);
        self.wakes(&self.is_answered);
    }

    /// No question gets an answer from now on.
    pub fn close(&self) {
        self.answerer.get_or_init(std::thread::current);
        self.wakes(&self.is_closed);
    }

    fn wakes(&self, says: &AtomicBool) {
        let asker = lock(&self.asker).clone();
        self.is_asked.store(false, Ordering::SeqCst);
        says.store(true, Ordering::SeqCst);
        if let Some(asker) = asker {
            asker.unpark();
        }
    }

    /// Copies this process: `None` in the copy, and in the first process the copy's id. The copy has this thread alone, and
    /// nobody waits there for the answer.
    ///
    /// # Errors
    ///
    /// If this isn't the thread that answers, if nobody waits, if there is a thread that nobody has named, or if the system makes no copy.
    #[cfg(target_os = "linux")]
    pub fn copy(&self) -> std::io::Result<Option<u32>> {
        let is_mine = self.answerer.get().map(Thread::id) == Some(std::thread::current().id());
        if !is_mine || !self.is_asked.load(Ordering::SeqCst) {
            return Err(std::io::Error::other(
                "nobody waits for this thread's answer",
            ));
        }
        let began = Instant::now();
        loop {
            let (now, expected) = (threads()?, self.asleep + 2);
            if now == expected {
                break;
            }
            if began.elapsed() > A_WHILE {
                let why = format!("the process has {now} threads, and not {expected}");
                return Err(std::io::Error::other(why));
            }
            std::thread::sleep(Duration::from_micros(200));
        }
        // SAFETY: the process has these two threads and those that `new` was told of, which share no lock with the copy. This one is
        // inside no lock. The other one waits in `ask`, since the flag is set
        // and only this thread takes it back. There it holds no lock and allocates nothing, and nobody can start a thread meanwhile.
        match unsafe { libc::fork() } {
            -1 => Err(std::io::Error::last_os_error()),
            pid => Ok(u32::try_from(pid).ok().filter(|&it| it > 0)),
        }
    }

    /// Elsewhere it isn't known what the system's allocator and libraries do in a copy.
    #[cfg(not(target_os = "linux"))]
    pub fn copy(&self) -> std::io::Result<Option<u32>> {
        _ = (A_WHILE, Instant::now);
        Err(std::io::ErrorKind::Unsupported.into())
    }
}

#[cfg(target_os = "linux")]
fn threads() -> std::io::Result<usize> {
    Ok(std::fs::read_dir("/proc/self/task")?.count())
}

fn lock<T>(it: &Mutex<T>) -> MutexGuard<'_, T> {
    it.lock().unwrap_or_else(PoisonError::into_inner)
}

/// All that the copy `pid` sends, until it closes its end. A copy that uses no processor time for as long as `at_most` is stuck, and
/// is ended.
///
/// # Errors
///
/// If the copy was stuck, or nothing more can be read.
#[cfg(target_os = "linux")]
pub fn read_all(
    from: &mut std::io::PipeReader,
    pid: u32,
    at_most: Duration,
) -> std::io::Result<Vec<u8>> {
    use std::io::Read;
    use std::os::fd::AsRawFd;

    let (mut all, mut some) = (Vec::new(), vec![0; 1 << 16]);
    let (mut used, mut since) = (None, Instant::now());
    loop {
        let mut wanted = libc::pollfd {
            fd: from.as_raw_fd(),
            events: libc::POLLIN,
            revents: 0,
        };
        // SAFETY: one entry, which lives as long as the call.
        let ready = unsafe { libc::poll(&raw mut wanted, 1, 1000) };
        if ready > 0 {
            match from.read(&mut some) {
                Ok(0) => return Ok(all),
                Ok(count) => all.extend_from_slice(&some[..count]),
                Err(why) if why.kind() == std::io::ErrorKind::Interrupted => {}
                Err(why) => return Err(why),
            }
            since = Instant::now();
            continue;
        }
        let now = processor_time(pid);
        if now.is_none() || now != used {
            (used, since) = (now, Instant::now());
        } else if since.elapsed() >= at_most {
            // SAFETY: the copy is a child that nobody has waited for yet, so the number is still its own.
            unsafe { libc::kill(pid.cast_signed(), libc::SIGKILL) };
            return Err(std::io::ErrorKind::TimedOut.into());
        }
    }
}

/// There is no copy to read from ([`Desk::copy`]).
///
/// # Errors
///
/// Always.
#[cfg(not(target_os = "linux"))]
pub fn read_all(_: &mut std::io::PipeReader, _: u32, _: Duration) -> std::io::Result<Vec<u8>> {
    Err(std::io::ErrorKind::Unsupported.into())
}

/// Of all its threads together, in the system's ticks.
#[cfg(target_os = "linux")]
fn processor_time(pid: u32) -> Option<(u64, u64)> {
    let line = std::fs::read_to_string(format!("/proc/{pid}/stat")).ok()?;
    // (the name stands in parentheses, and may have blanks and parentheses itself)
    let mut words = line.rsplit_once(')')?.1.split_whitespace().skip(11);
    Some((words.next()?.parse().ok()?, words.next()?.parse().ok()?))
}

/// Waits until the copy `pid` has ended. Whether it ended by itself, with the status 0.
pub fn wait_for(pid: u32) -> bool {
    let mut status = 0;
    loop {
        // SAFETY: `status` has room for the answer, and the call touches no other memory of ours.
        let ended = unsafe { libc::waitpid(pid.cast_signed(), &raw mut status, 0) };
        let was_cut_off = std::io::Error::last_os_error().raw_os_error() == Some(libc::EINTR);
        if ended != -1 || !was_cut_off {
            return ended != -1 && status == 0;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::Arc;

    #[test]
    fn each_question_gets_its_answer() {
        let desk = Arc::new(Desk::<u32, u32>::new(0));
        let theirs = Arc::clone(&desk);
        let answers = std::thread::spawn(move || {
            for _ in 0..1000 {
                let question = theirs.next();
                theirs.answer(question + 1);
            }
            theirs.close();
        });
        for n in 0..1000 {
            assert_eq!(desk.ask(n), Ok(n + 1));
        }
        assert_eq!(desk.ask(7), Err(Some(7)));
        answers.join().expect("it ends");
    }

    #[test]
    fn no_copy_while_nobody_waits_or_with_a_third_thread() {
        let desk = Arc::new(Desk::<(), bool>::new(0));
        let theirs = Arc::clone(&desk);
        let answers = std::thread::spawn(move || {
            theirs.next();
            // (the tests' own threads are here too)
            let refused = theirs.copy().is_err();
            theirs.answer(refused);
            assert!(theirs.copy().is_err());
        });
        assert_eq!(desk.ask(()), Ok(true));
        assert!(desk.copy().is_err());
        answers.join().expect("it ends");
    }
}
