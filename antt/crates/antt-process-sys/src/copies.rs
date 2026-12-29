// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that copies itself, so that each copy goes on with work of its own from where the process has come.
//!
//! A copy has only the thread that made it. A lock that another thread held stays held there forever, also one of the allocator
//! or of std. So there may be no other thread but those that the host names as it begins ([`Sleepers`]): each only waits, outside
//! of any lock, for the end of the thread that copies.

use std::time::{Duration, Instant};

/// How long a copy waits for threads that are about to end.
const A_WHILE: Duration = Duration::from_secs(2);

/// The threads that may live beside the one that copies, and where each sleeps: the system call, what it was given, and the place
/// in the code.
pub struct Sleepers(Vec<(u32, String)>);

#[cfg(target_os = "linux")]
impl Sleepers {
    /// Those of these numbers ([`own_thread`]). It waits a while until they sleep.
    ///
    /// The caller promises that each waits from now on, outside of any lock, for the caller's end or word. Whether it still sleeps
    /// at that place is looked at before each copy, so what it did before or does later isn't part of the promise.
    ///
    /// # Errors
    ///
    /// If one doesn't sleep, or the system doesn't say where.
    pub fn new(numbers: &[u32]) -> std::io::Result<Sleepers> {
        let began = Instant::now();
        let mut all = Vec::new();
        for &number in numbers {
            let place = loop {
                if let Some(place) = place_of(number)? {
                    break place;
                }
                if began.elapsed() > A_WHILE {
                    let why = format!("the process's thread {number} doesn't sleep");
                    return Err(std::io::Error::other(why));
                }
                std::thread::sleep(Duration::from_micros(200));
            };
            all.push((number, place));
        }
        Ok(Sleepers(all))
    }

    /// Copies this process: `None` in the copy, and in the first process the copy's id. The copy has this thread alone.
    ///
    /// # Errors
    ///
    /// If there is another thread, if a named one isn't asleep at its place, or if the system makes no copy.
    pub fn copy(&self) -> std::io::Result<Option<u32>> {
        self.are_alone()?;
        let own = std::process::id();
        // SAFETY: the process has this thread and the named ones, and nobody can start another meanwhile. This one is inside no
        // lock. Each named one sleeps where it slept when the host named it, which `new` asks to be no place inside a lock, and
        // only this thread can wake it.
        match unsafe { libc::fork() } {
            -1 => Err(std::io::Error::last_os_error()),
            0 => {
                ends_with(own);
                Ok(None)
            }
            pid => Ok(u32::try_from(pid).ok().filter(|&it| it > 0)),
        }
    }

    /// Other threads that are about to end may do so.
    fn are_alone(&self) -> std::io::Result<()> {
        let mut expected = Vec::from_iter(self.0.iter().map(|it| it.0));
        expected.push(own_thread());
        expected.sort_unstable();
        let began = Instant::now();
        loop {
            let now = threads()?;
            if now == expected {
                break;
            }
            if began.elapsed() > A_WHILE {
                let why = format!(
                    "the process has {} threads, and not the {} that belong here",
                    now.len(),
                    expected.len()
                );
                return Err(std::io::Error::other(why));
            }
            std::thread::sleep(Duration::from_micros(200));
        }
        for (number, place) in &self.0 {
            if place_of(*number)?.as_ref() != Some(place) {
                let why = format!("the process's thread {number} isn't asleep where it was");
                return Err(std::io::Error::other(why));
            }
        }
        Ok(())
    }
}

/// Has the system end this copy when the thread that made it ends, and so with the process `parent`.
#[cfg(target_os = "linux")]
fn ends_with(parent: u32) {
    // SAFETY: neither call touches memory of ours. If the parent has ended before the first took hold, the second shows it.
    let has_parent = unsafe {
        libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGKILL) == 0
            && libc::getppid().cast_unsigned() == parent
    };
    if !has_parent {
        crate::exit_now(1);
    }
}

/// Elsewhere it isn't known what the system's allocator and libraries do in a copy.
#[cfg(not(target_os = "linux"))]
impl Sleepers {
    /// # Errors
    ///
    /// Always.
    pub fn new(_: &[u32]) -> std::io::Result<Sleepers> {
        _ = (A_WHILE, Instant::now);
        let why = "only on Linux can a process that holds a library copy itself";
        Err(std::io::Error::other(why))
    }

    /// # Errors
    ///
    /// Always.
    pub fn copy(&self) -> std::io::Result<Option<u32>> {
        _ = &self.0;
        Err(std::io::ErrorKind::Unsupported.into())
    }
}

/// `None` unless it waits in the call that a thread sleeps in until another one wakes it.
#[cfg(target_os = "linux")]
fn place_of(number: u32) -> std::io::Result<Option<String>> {
    let line = std::fs::read_to_string(format!("/proc/self/task/{number}/syscall"))?;
    let is_asleep = line.split(' ').next() == Some(&libc::SYS_futex.to_string());
    Ok(is_asleep.then_some(line))
}

/// The system's number of this thread. The first one's is the process's id.
#[cfg(target_os = "linux")]
pub fn own_thread() -> u32 {
    // SAFETY: it takes nothing, always succeeds, and touches no memory.
    unsafe { libc::gettid() }.cast_unsigned()
}

/// Only [`Sleepers`] asks for it, and there are none here.
#[cfg(not(target_os = "linux"))]
pub fn own_thread() -> u32 {
    std::process::id()
}

#[cfg(target_os = "linux")]
fn threads() -> std::io::Result<Vec<u32>> {
    let mut all = Vec::new();
    for entry in std::fs::read_dir("/proc/self/task")? {
        let number = entry?.file_name().to_str().and_then(|it| it.parse().ok());
        all.push(number.ok_or(std::io::ErrorKind::InvalidData)?);
    }
    all.sort_unstable();
    Ok(all)
}

/// All that the copy `pid` sends, until it closes its end. A copy that uses no processor time for as long as `at_most` is stuck, and
/// is ended.
///
/// # Errors
///
/// If the copy was stuck, or nothing more can be read. It is ended then.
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
                Err(why) => {
                    end(pid);
                    return Err(why);
                }
            }
            since = Instant::now();
            continue;
        }
        let now = processor_time(pid);
        if now.is_none() || now != used {
            (used, since) = (now, Instant::now());
        } else if since.elapsed() >= at_most {
            end(pid);
            return Err(std::io::ErrorKind::TimedOut.into());
        }
    }
}

#[cfg(target_os = "linux")]
fn end(pid: u32) {
    // SAFETY: the copy is a child that nobody has waited for yet, so the number is still its own.
    unsafe { libc::kill(pid.cast_signed(), libc::SIGKILL) };
}

/// There is no copy to read from ([`Sleepers::copy`]).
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

/// The pages that this process alone has, of memory that it may write: from where to where. In a copy these are the ones that it
/// has written or made since.
///
/// It is only a hint for [`makes_own`], so whatever the system doesn't tell is left out.
#[cfg(target_os = "linux")]
pub fn own_pages() -> Vec<(u64, u64)> {
    use std::os::unix::fs::FileExt;

    const PAGE: u64 = 4096;
    const IS_THERE: u64 = 1 << 63;
    const IS_ALONE: u64 = 1 << 56;
    let Ok(maps) = std::fs::read_to_string("/proc/self/maps") else {
        return Vec::new();
    };
    let Ok(pages) = std::fs::File::open("/proc/self/pagemap") else {
        return Vec::new();
    };
    let (mut all, mut some) = (Vec::<(u64, u64)>::new(), vec![0; 1 << 16]);
    for line in maps.lines() {
        let mut words = line.split(' ');
        let (place, may) = (words.next().unwrap_or_default(), words.next());
        let number = |it: &str| u64::from_str_radix(it, 16).ok();
        let Some((from, to)) = place
            .split_once('-')
            .and_then(|(a, b)| number(a).zip(number(b)))
        else {
            continue;
        };
        if may != Some("rw-p") {
            continue;
        }
        let mut at = from / PAGE;
        while at < to / PAGE {
            let count = some.len().min((to / PAGE - at) as usize * 8);
            let Ok(read @ 8..) = pages.read_at(&mut some[..count], at * 8) else {
                break;
            };
            for (entry, page) in some[..read].chunks_exact(8).zip(at..) {
                let entry = u64::from_le_bytes(entry.try_into().unwrap_or_default());
                if entry & IS_THERE == 0 || entry & IS_ALONE == 0 {
                    continue;
                }
                let place = page * PAGE;
                match all.last_mut() {
                    Some(last) if last.1 == place => last.1 += PAGE,
                    _ => all.push((place, place + PAGE)),
                }
            }
            at += read as u64 / 8;
        }
    }
    all
}

/// Has the system give this process pages of its own there, as a write would, but with nothing written: each has what it had. What
/// isn't mapped, or can't be written, is passed over, and an old system does nothing. So many bytes were given.
#[cfg(target_os = "linux")]
pub fn makes_own(pages: &[(u64, u64)]) -> u64 {
    let mut given = 0;
    for &(from, to) in pages {
        let at = std::ptr::with_exposed_provenance_mut(from as usize);
        // SAFETY: this advice changes no byte and no mapping, wherever it points (madvise(2), Linux 5.14).
        let done = unsafe { libc::madvise(at, (to - from) as usize, libc::MADV_POPULATE_WRITE) };
        given += if done == 0 { to - from } else { 0 };
    }
    given
}

/// TRIAL. Page faults, and microseconds in the program and in the system, of all threads.
#[cfg(target_os = "linux")]
pub fn usage() -> (i64, i64, i64) {
    let mut it = std::mem::MaybeUninit::<libc::rusage>::zeroed();
    // SAFETY: there is room for the answer, and zeroes are one.
    let it = unsafe {
        libc::getrusage(libc::RUSAGE_SELF, it.as_mut_ptr());
        it.assume_init()
    };
    let micros = |it: libc::timeval| it.tv_sec * 1_000_000 + it.tv_usec;
    (it.ru_minflt, micros(it.ru_utime), micros(it.ru_stime))
}

#[cfg(not(target_os = "linux"))]
pub fn own_pages() -> Vec<(u64, u64)> {
    Vec::new()
}

#[cfg(not(target_os = "linux"))]
pub fn makes_own(_: &[(u64, u64)]) -> u64 {
    0
}

/// TRIAL.
#[cfg(not(target_os = "linux"))]
pub fn usage() -> (i64, i64, i64) {
    (0, 0, 0)
}
