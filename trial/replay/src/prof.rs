//! Samples of this process's own stacks, by processor time. The frame pointers are followed, which code for arm64 on macOS keeps.
use std::cell::UnsafeCell;
use std::io::Write;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering::*};

#[repr(C)]
struct State { x: [u64; 29], fp: u64, lr: u64, sp: u64, pc: u64 }
#[repr(C)]
struct Machine { fault: [u64; 2], state: State }
#[repr(C)]
struct Context { onstack: i32, mask: u32, stack: libc::stack_t, link: *mut Context, size: usize, machine: *mut Machine }
#[repr(C)]
struct Every { each: libc::timeval, next: libc::timeval }
const PROF: i32 = 2;
unsafe extern "C" {
    fn setitimer(which: i32, new: *const Every, old: *mut Every) -> i32;
}

const DEEP: usize = 64;
const MOST: usize = 1 << 19;
struct Room(UnsafeCell<Vec<[usize; DEEP]>>);
unsafe impl Sync for Room {}
static ROOM: Room = Room(UnsafeCell::new(Vec::new()));
static NEXT: AtomicUsize = AtomicUsize::new(0);
static ON: AtomicBool = AtomicBool::new(false);

extern "C" fn hit(_: i32, _: *mut libc::siginfo_t, context: *mut libc::c_void) {
    if !ON.load(Relaxed) { return }
    let at = NEXT.fetch_add(1, Relaxed);
    if at >= MOST { return }
    unsafe {
        let state = &(*(*context.cast::<Context>()).machine).state;
        let row = (*ROOM.0.get()).as_mut_ptr().add(at);
        let row = &mut *row;
        (row[0], row[1]) = (state.pc as usize, state.lr as usize);
        let mut fp = state.fp as usize;
        for slot in &mut row[2..] {
            if fp == 0 || fp & 7 != 0 { break }
            let [below, back] = *(fp as *const [usize; 2]);
            *slot = back;
            if below <= fp { break }
            fp = below;
        }
    }
}

pub fn begin(every_us: i32) {
    unsafe {
        *ROOM.0.get() = vec![[0; DEEP]; MOST];
        let mut act: libc::sigaction = std::mem::zeroed();
        act.sa_sigaction = hit as *const () as usize;
        act.sa_flags = libc::SA_SIGINFO | libc::SA_RESTART;
        assert_eq!(libc::sigaction(libc::SIGPROF, &act, std::ptr::null_mut()), 0);
        let each = libc::timeval { tv_sec: 0, tv_usec: every_us };
        let every = Every { each, next: each };
        assert_eq!(setitimer(PROF, &every, std::ptr::null_mut()), 0);
    }
}

/// Only within the exchanges.
pub fn during(on: bool) {
    ON.store(on, Relaxed);
}

/// The main thread takes no signal.
pub fn not_here() {
    unsafe {
        let mut set: libc::sigset_t = std::mem::zeroed();
        libc::sigemptyset(&mut set);
        libc::sigaddset(&mut set, libc::SIGPROF);
        assert_eq!(libc::pthread_sigmask(libc::SIG_BLOCK, &set, std::ptr::null_mut()), 0);
    }
}

/// Each sample as a line of addresses in hexadecimal, and first the address at which `main` was loaded less that in the file.
pub fn end(to: &str) {
    during(false);
    let slide = unsafe { libc::_dyld_get_image_vmaddr_slide(0) };
    let mut out = std::io::BufWriter::new(std::fs::File::create(to).expect("a file"));
    writeln!(out, "slide {slide:x}").expect("out");
    let rows = &unsafe { &*ROOM.0.get() }[..NEXT.load(SeqCst).min(MOST)];
    for row in rows {
        let all: Vec<String> = row.iter().take_while(|&&it| it != 0).map(|it| format!("{it:x}")).collect();
        writeln!(out, "{}", all.join(" ")).expect("out");
    }
}
