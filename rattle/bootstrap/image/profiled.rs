// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Says who holds the memory of the compiler's process, for a trial. Nothing that we publish has it.
//!
//! It stands in front of the image's allocator, and is off unless RATTLED_HEAP_PROFILE names a folder. Then
//!
//! - it counts each block exactly: how many of each size are out, and their bytes;
//! - it notes the callers of some blocks. A block of `s` bytes is noted with the chance 1 - exp(-s / EVERY), so its weight is
//!   s / (1 - exp(-s / EVERY)), and the sum of the weights estimates the bytes that are out. Blocks over 1 MiB are all noted;
//! - it notes each mapping that AnTT makes itself, such as a table of terms. Of those only the pages count;
//! - twice a second it writes what Linux says that the process holds. Every few seconds, and whenever that has grown by
//!   GROWN, it writes all: which noted blocks are out, and how many pages of each kind of memory are there.
//!
//! The file `dump` has lines of words. README.md beside this says what each means, and tables.py reads them.

use crate::allocator::{Allocator, CLASSES, LARGEST, class_of, size_of_class};
use std::alloc::{GlobalAlloc, Layout};
use std::cell::Cell;
use std::collections::{HashMap, HashSet};
use std::ffi::{c_char, c_int, c_long, c_void};
use std::fmt::Write as _;
use std::fs::File;
use std::io::{Read, Write};
use std::os::unix::fs::FileExt;
use std::ptr::null_mut;
use std::ptr;
use std::sync::atomic::{AtomicBool, AtomicI64, AtomicU8, AtomicU64, AtomicUsize, Ordering::Relaxed};
use std::sync::{Mutex, MutexGuard, PoisonError};

const EVERY: f64 = 1048576.0;
/// Of each stack this many of the innermost callers, and that many of the outermost.
const INNER: usize = 44;
const OUTER: usize = 20;
/// No stack is followed further than this.
const DEEPEST: usize = 400;
const BUCKETS: usize = 1 << 14;
const SHARDS: usize = 64;
const LOOK: u64 = 500_000;
const DUMP: u64 = 5_000_000;
/// In KiB.
const GROWN: i64 = 128 << 10;
/// A noted block of less than a page gets one of its own, so that an address says whether a block can be a noted one.
const PAGE: usize = 4096;

static INSIDE: Allocator = Allocator;
/// 0: not asked yet. 1: no. 2: yes.
static WANTED: AtomicU8 = AtomicU8::new(0);
static FOLDER: Mutex<String> = Mutex::new(String::new());

#[repr(align(128))]
struct Shard {
    /// The last class is for blocks that come from libc.
    blocks: [AtomicI64; CLASSES + 1],
    bytes: [AtomicI64; CLASSES + 1],
}
static OUT: [Shard; SHARDS] =
    [const { Shard { blocks: [const { AtomicI64::new(0) }; CLASSES + 1], bytes: [const { AtomicI64::new(0) }; CLASSES + 1] } }; SHARDS];
static MADE: AtomicU64 = AtomicU64::new(0);
static NOTED: AtomicU64 = AtomicU64::new(0);
/// What noted blocks take beyond what they would have taken.
static EXTRA: AtomicI64 = AtomicI64::new(0);

/// How many spans of each class are in use.
pub static SPANS: [AtomicI64; CLASSES] = [const { AtomicI64::new(0) }; CLASSES];
/// Bytes of free spans that keep their pages, and of those that gave them back.
pub static POOLED: AtomicI64 = AtomicI64::new(0);
pub static RELEASED: AtomicI64 = AtomicI64::new(0);
/// How many gave theirs back. The first page of each comes again at once, for the list of them.
pub static RELEASED_SPANS: AtomicI64 = AtomicI64::new(0);
static CHUNKS: [(AtomicUsize, AtomicUsize); 4096] = [const { (AtomicUsize::new(0), AtomicUsize::new(0)) }; 4096];
static CHUNK_COUNT: AtomicUsize = AtomicUsize::new(0);

/// The allocator has mapped this. It never gives it back.
pub fn chunk(start: *mut u8, size: usize) {
    let (at, len) = &CHUNKS[CHUNK_COUNT.fetch_add(1, Relaxed)];
    len.store(size, Relaxed);
    at.store(start.addr(), Relaxed);
}

struct Node {
    next: *mut Node,
    block: usize,
    /// As it was asked for, and as the allocator has it.
    asked: Layout,
    given: Layout,
    weight: f64,
    /// It isn't the allocator's.
    is_mapping: bool,
    /// The declaration that its thread was at.
    label: u32,
    born: u64,
    thread: u32,
    depth: u32,
    kept: u32,
    callers: [usize; INNER + OUTER],
}

struct Bucket(*mut Node);
struct Spare(*mut Node, usize, usize);
// SAFETY: what they point to is touched only under their locks.
unsafe impl Send for Bucket {}
unsafe impl Send for Spare {}
static TABLE: [Mutex<Bucket>; BUCKETS] = [const { Mutex::new(Bucket(null_mut())) }; BUCKETS];
static SPARE: Mutex<Spare> = Mutex::new(Spare(null_mut(), 0, 0));

struct Stack {
    low: usize,
    size: usize,
    thread: u32,
}
static STACKS: Mutex<Vec<Stack>> = Mutex::new(Vec::new());
struct Writer {
    file: File,
    /// The stacks that the file has.
    known: HashSet<u64>,
    /// How many names of declarations it has.
    named: usize,
    number: u64,
    started: u64,
}
static WRITER: Mutex<Option<Writer>> = Mutex::new(None);
static NEXT_LOOK: AtomicU64 = AtomicU64::new(0);
static NEXT_DUMP: AtomicU64 = AtomicU64::new(0);
static MOST: AtomicI64 = AtomicI64::new(0);
static THREADS: AtomicUsize = AtomicUsize::new(0);

struct State {
    left: Cell<f64>,
    seed: Cell<u64>,
    shard: Cell<usize>,
    /// This thread is at work in here, so its blocks are this file's own.
    busy: Cell<bool>,
    thread: Cell<u32>,
    label: Cell<u32>,
}
/// The names of the declarations in the order in which they began, each with its time and thread. The first has number 1.
static LABELS: Mutex<Vec<(u64, u32, String)>> = Mutex::new(Vec::new());
thread_local! {
    // It has no destructor, so it can be used while its thread ends.
    static STATE: State =
        const { State { left: Cell::new(0.0), seed: Cell::new(0), shard: Cell::new(0), busy: Cell::new(false), thread: Cell::new(0), label: Cell::new(0) } };
}

unsafe extern "C" {
    fn open(path: *const c_char, flags: c_int, ...) -> c_int;
    fn read(file: c_int, to: *mut c_void, size: usize) -> isize;
    fn close(file: c_int) -> c_int;
    /// What libc's own `mmap` is, since this file has another.
    #[link_name = "__mmap"]
    fn map_pages(at: *mut u8, length: usize, protection: c_int, flags: c_int, file: c_int, offset: i64) -> *mut u8;
    fn pthread_self() -> *mut c_void;
}
#[cfg(target_os = "linux")]
unsafe extern "C" {
    fn syscall(number: c_long, ...) -> c_long;
    fn pthread_getattr_np(thread: *mut c_void, attributes: *mut c_void) -> c_int;
    fn pthread_attr_getstack(attributes: *const c_void, low: *mut *mut c_void, size: *mut usize) -> c_int;
    fn pthread_attr_destroy(attributes: *mut c_void) -> c_int;
}
unsafe extern "C-unwind" {
    fn _Unwind_Backtrace(each: extern "C-unwind" fn(*mut c_void, *mut c_void) -> c_int, to: *mut c_void) -> c_int;
    fn _Unwind_GetIP(context: *mut c_void) -> usize;
}

/// This thread's number, and where its stack is. The main thread's has a name in /proc, and asking for it takes long.
#[cfg(target_os = "linux")]
fn this_thread() -> Stack {
    const GETTID: c_long = 186;
    // SAFETY: all of these only ask. `attributes` is larger than what musl writes.
    unsafe {
        let (mut attributes, mut low, mut size) = ([0u64; 32], null_mut(), 0);
        let to: *mut c_void = attributes.as_mut_ptr().cast();
        let thread = syscall(GETTID) as u32;
        if thread != std::process::id() && pthread_getattr_np(pthread_self(), to) == 0 {
            pthread_attr_getstack(to, &mut low, &mut size);
            pthread_attr_destroy(to);
        }
        Stack { low: low.addr(), size, thread }
    }
}

/// Only for the self-test's run on a Mac.
#[cfg(not(target_os = "linux"))]
fn this_thread() -> Stack {
    Stack { low: 0, size: 0, thread: unsafe { pthread_self() }.addr() as u32 }
}

fn lock<T>(mutex: &Mutex<T>) -> MutexGuard<'_, T> {
    mutex.lock().unwrap_or_else(PoisonError::into_inner)
}

pub fn now() -> u64 {
    // SAFETY: a clock has no conditions.
    let mut time = [0i64; 2];
    unsafe extern "C" {
        fn clock_gettime(clock: c_int, to: *mut [i64; 2]) -> c_int;
    }
    unsafe { clock_gettime(1, &mut time) };
    time[0] as u64 * 1_000_000 + time[1] as u64 / 1000
}

/// The first block of the process asks, when libc may not know the variables yet. So this reads them from Linux.
#[cold]
fn ask() -> bool {
    let mut all = [0u8; 1 << 16];
    let mut len = 0;
    unsafe {
        let file = open(c"/proc/self/environ".as_ptr(), 0);
        while file >= 0 && len < all.len() {
            let n = read(file, all[len..].as_mut_ptr().cast(), all.len() - len);
            if n <= 0 {
                break;
            }
            len += n as usize;
        }
        if file >= 0 {
            close(file);
        }
    }
    let name = b"RATTLED_HEAP_PROFILE=";
    let found = all[..len].split(|&it| it == 0).find_map(|it| it.strip_prefix(name)).filter(|it| !it.is_empty());
    if WANTED.compare_exchange(0, 1, Relaxed, Relaxed).is_ok() && found.is_some() {
        // (WANTED is 1 now, so that these blocks don't count)
        *lock(&FOLDER) = String::from_utf8_lossy(found.unwrap_or_default()).into_owned();
        WANTED.store(2, Relaxed);
    }
    WANTED.load(Relaxed) == 2
}

#[inline(always)]
fn is_on() -> bool {
    match WANTED.load(Relaxed) {
        1 => false,
        2 => true,
        _ => ask(),
    }
}

/// A look is being written, and no other thread gets or frees a block until it is done. So what it says is from one moment.
static PAUSED: AtomicBool = AtomicBool::new(false);

/// Whether this thread's blocks are counted now. It waits for a look that is being written. Who is at work in here doesn't, as the
/// writer may need a lock that it has.
#[inline(always)]
fn counts(state: &State) -> bool {
    if !is_on() || state.busy.get() {
        return false;
    }
    while PAUSED.load(Relaxed) {
        std::thread::sleep(std::time::Duration::from_micros(500));
    }
    true
}

fn index(layout: Layout) -> usize {
    class_of(layout).unwrap_or(CLASSES)
}

/// What a block of the allocator's takes, or of libc's about.
fn taken(layout: Layout) -> i64 {
    class_of(layout).map_or(layout.size(), size_of_class) as i64
}

fn count(state: &State, layout: Layout, by: i64) {
    let (shard, class) = (&OUT[state.shard.get()], index(layout));
    shard.blocks[class].fetch_add(by, Relaxed);
    shard.bytes[class].fetch_add(by * layout.size() as i64, Relaxed);
}

fn random(state: &State) -> f64 {
    let mut it = state.seed.get();
    it ^= it << 13;
    it ^= it >> 7;
    it ^= it << 17;
    state.seed.set(it);
    (it >> 11) as f64 / (1u64 << 53) as f64
}

fn gap(state: &State) -> f64 {
    -EVERY * (1.0 - random(state)).ln()
}

/// The thread's first block.
#[cold]
fn begin(state: &State) {
    let number = THREADS.fetch_add(1, Relaxed);
    state.shard.set(number % SHARDS);
    let stack = this_thread();
    let thread = stack.thread;
    state.thread.set(thread);
    state.seed.set((number as u64 + 1).wrapping_mul(0x9e37_79b9_7f4a_7c15) | 1);
    for _ in 0..8 {
        random(state);
    }
    state.left.set(gap(state));
    if stack.size > 0 {
        let mut all = lock(&STACKS);
        // (one that lay there has ended)
        all.retain(|it| it.low + it.size <= stack.low || stack.low + stack.size <= it.low);
        all.push(stack);
    }
}

struct Trace {
    callers: [usize; INNER + OUTER],
    depth: usize,
}

extern "C-unwind" fn step(context: *mut c_void, to: *mut c_void) -> c_int {
    // SAFETY: `trace` below passes this.
    let (trace, ip) = unsafe { (&mut *to.cast::<Trace>(), _Unwind_GetIP(context)) };
    let at = if trace.depth < INNER { trace.depth } else { INNER + (trace.depth - INNER) % OUTER };
    trace.callers[at] = ip;
    trace.depth += 1;
    if trace.depth < DEEPEST && ip != 0 { 0 } else { 5 }
}

/// The innermost callers in their order, then the outermost in theirs. Gives how many there are, and how deep the stack is.
#[inline(never)]
fn trace() -> ([usize; INNER + OUTER], usize, usize) {
    let mut trace = Trace { callers: [0; INNER + OUTER], depth: 0 };
    // SAFETY: `step` gets what it expects.
    unsafe { _Unwind_Backtrace(step, (&raw mut trace).cast()) };
    let Trace { mut callers, depth } = trace;
    if depth > INNER + OUTER {
        callers[INNER..].rotate_left((depth - INNER) % OUTER);
    }
    (callers, depth.min(INNER + OUTER), depth)
}

fn bucket(block: usize) -> MutexGuard<'static, Bucket> {
    lock(&TABLE[((block >> 4).wrapping_mul(0x9e37_79b9_7f4a_7c15) >> 40) % BUCKETS])
}

fn new_node() -> *mut Node {
    let mut spare = lock(&SPARE);
    if !spare.0.is_null() {
        let node = spare.0;
        spare.0 = unsafe { (*node).next };
        return node;
    }
    if spare.2 == 0 {
        let at = unsafe { map_pages(null_mut(), 1 << 20, 3, 0x22, -1, 0) };
        if at.addr() == usize::MAX {
            return null_mut();
        }
        (spare.1, spare.2) = (at.expose_provenance(), (1 << 20) / size_of::<Node>());
    }
    let node = spare.1;
    spare.1 += size_of::<Node>();
    spare.2 -= 1;
    std::ptr::with_exposed_provenance_mut(node)
}

fn note(block: *mut u8, asked: Layout, given: Layout, weight: f64, state: &State, is_mapping: bool) {
    let (thread, label) = (state.thread.get(), state.label.get());
    let node = new_node();
    if node.is_null() {
        return;
    }
    let (callers, kept, depth) = trace();
    let mut bucket = bucket(block.addr());
    let (depth, kept) = (depth as u32, kept as u32);
    unsafe { node.write(Node { next: bucket.0, block: block.addr(), asked, given, weight, is_mapping, label, born: now(), thread, depth, kept, callers }) };
    bucket.0 = node;
    NOTED.fetch_add(1, Relaxed);
    EXTRA.fetch_add(taken(given) - taken(asked), Relaxed);
}

/// If the block was noted, this forgets it and gives its layout.
fn forget(block: *mut u8) -> Option<Layout> {
    let mut bucket = bucket(block.addr());
    let mut link = &raw mut bucket.0;
    unsafe {
        while !(*link).is_null() {
            let node = *link;
            if (*node).block == block.addr() {
                *link = (*node).next;
                let (asked, given) = ((*node).asked, (*node).given);
                drop(bucket);
                EXTRA.fetch_sub(taken(given) - taken(asked), Relaxed);
                let mut spare = lock(&SPARE);
                (*node).next = spare.0;
                spare.0 = node;
                return Some(given);
            }
            link = &raw mut (*node).next;
        }
    }
    None
}

fn can_be_noted(block: *mut u8, layout: Layout) -> bool {
    layout.size() >= PAGE || block.addr() % PAGE == 0
}

/// How the block is to be made, with its weight if it is to be noted.
#[inline(always)]
fn choose(state: &State, layout: Layout) -> (Layout, Option<f64>) {
    let size = layout.size();
    if state.seed.get() == 0 {
        state.busy.set(true);
        begin(state);
        state.busy.set(false);
    }
    if size > LARGEST {
        return (layout, Some(size as f64));
    }
    let left = state.left.get() - size as f64;
    if left > 0.0 {
        state.left.set(left);
        return (layout, None);
    }
    state.left.set(gap(state));
    let weight = size as f64 / -(-(size as f64) / EVERY).exp_m1();
    let given = if size >= PAGE { layout } else { Layout::from_size_align(size, layout.align().max(PAGE)).unwrap_or(layout) };
    (given, Some(weight))
}

/// What follows a new block. `made` is null if there is none.
#[inline(always)]
fn finish(state: &State, made: *mut u8, asked: Layout, given: Layout, weight: Option<f64>) {
    if made.is_null() {
        return;
    }
    count(state, asked, 1);
    if let Some(weight) = weight {
        state.busy.set(true);
        note(made, asked, given, weight, state, false);
        MADE.fetch_add(weight as u64, Relaxed);
        look();
        state.busy.set(false);
    }
}

pub struct Profiled;

unsafe impl GlobalAlloc for Profiled {
    #[inline(never)]
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        STATE.with(|state| {
            if !counts(state) {
                return unsafe { INSIDE.alloc(layout) };
            }
            let (given, weight) = choose(state, layout);
            let made = unsafe { INSIDE.alloc(given) };
            finish(state, made, layout, given, weight);
            made
        })
    }

    #[inline(never)]
    unsafe fn dealloc(&self, block: *mut u8, layout: Layout) {
        STATE.with(|state| {
            if !counts(state) {
                return unsafe { INSIDE.dealloc(block, layout) };
            }
            count(state, layout, -1);
            let given = if can_be_noted(block, layout) { forget(block) } else { None };
            unsafe { INSIDE.dealloc(block, given.unwrap_or(layout)) }
        })
    }

    #[inline(never)]
    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        STATE.with(|state| {
            if !counts(state) {
                return unsafe { INSIDE.alloc_zeroed(layout) };
            }
            let (given, weight) = choose(state, layout);
            let made = unsafe { INSIDE.alloc_zeroed(given) };
            finish(state, made, layout, given, weight);
            made
        })
    }

    #[inline(never)]
    unsafe fn realloc(&self, block: *mut u8, layout: Layout, size: usize) -> *mut u8 {
        STATE.with(|state| unsafe {
            if !counts(state) {
                return INSIDE.realloc(block, layout, size);
            }
            let asked = Layout::from_size_align_unchecked(size, layout.align());
            let (given, weight) = choose(state, asked);
            let noted = if can_be_noted(block, layout) { forget(block) } else { None };
            let old = noted.unwrap_or(layout);
            let moved = if old.align() == given.align() {
                INSIDE.realloc(block, old, size)
            } else {
                let to = INSIDE.alloc(given);
                if !to.is_null() {
                    std::ptr::copy_nonoverlapping(block, to, layout.size().min(size));
                    INSIDE.dealloc(block, old);
                }
                to
            };
            if !moved.is_null() {
                count(state, layout, -1);
            }
            finish(state, moved, asked, given, weight);
            moved
        })
    }
}

/// AnTT's kernels and tables map memory by these, and never touch most of it. libc's allocator and its threads use its own names.
#[cfg(target_os = "linux")]
mod mappings {
    use super::*;

    unsafe extern "C" {
        fn __munmap(at: *mut u8, length: usize) -> c_int;
    }
    /// The start of each that is noted.
    static ALL: Mutex<Vec<(usize, usize)>> = Mutex::new(Vec::new());

    #[unsafe(no_mangle)]
    unsafe extern "C" fn mmap(at: *mut u8, length: usize, protection: c_int, flags: c_int, file: c_int, offset: i64) -> *mut u8 {
        let made = unsafe { map_pages(at, length, protection, flags, file, offset) };
        STATE.with(|state| {
            let Ok(layout) = Layout::from_size_align(length, PAGE) else { return };
            if file != -1 || made.addr() == usize::MAX || !is_on() || state.busy.get() {
                return;
            }
            state.busy.set(true);
            if state.seed.get() == 0 {
                begin(state);
            }
            let mut all = lock(&ALL);
            note(made, layout, layout, 0.0, state, true);
            all.push((made.addr(), length));
            drop(all);
            state.busy.set(false);
        });
        made
    }

    #[unsafe(no_mangle)]
    unsafe extern "C" fn munmap(at: *mut u8, length: usize) -> c_int {
        STATE.with(|state| {
            if !is_on() || state.busy.get() {
                return;
            }
            state.busy.set(true);
            let mut all = lock(&ALL);
            if let Some(i) = all.iter().rposition(|it| it.0 <= at.addr() && at.addr() < it.0 + it.1) {
                // (AnTT gives back none in parts)
                let (start, _) = all.swap_remove(i);
                forget(ptr::with_exposed_provenance_mut(start));
            }
            drop(all);
            state.busy.set(false);
        });
        unsafe { __munmap(at, length) }
    }
}

/// What Linux says of the process, in KiB: resident, swapped out, and resident for files.
fn held() -> (i64, i64, i64) {
    let text = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
    let of = |name: &str| {
        let line = text.lines().find_map(|it| it.strip_prefix(name));
        line.and_then(|it| it.split_whitespace().next()?.parse().ok()).unwrap_or(0)
    };
    (of("VmRSS:"), of("VmSwap:"), of("RssFile:") + of("RssShmem:"))
}

/// Whether it is time, and this thread is the one to do it.
fn is_due(next: &AtomicU64, now: u64, every: u64) -> bool {
    let due = next.load(Relaxed);
    now >= due && next.compare_exchange(due, now + every, Relaxed, Relaxed).is_ok()
}

fn look() {
    if is_due(&NEXT_LOOK, now(), LOOK)
        && let Ok(mut writer) = WRITER.try_lock()
    {
        write(&mut writer, None);
    }
}

/// What the process holds, and all else if it is time for that or if this has a name.
fn write(writer: &mut Option<Writer>, name: Option<&str>) {
    let now = now();
    let (resident, swapped, files) = held();
    let has_grown = resident + swapped > MOST.load(Relaxed) + GROWN;
    if writer.is_none() {
        let name = format!("{}/dump", lock(&FOLDER));
        let Ok(file) = File::create(name) else { return WANTED.store(1, Relaxed) };
        *writer = Some(Writer { file, known: HashSet::new(), named: 0, number: 0, started: now });
    }
    let Some(Writer { file, known, named, number, started }) = writer else { return };
    _ = file.write_all(format!("R {now} {resident} {swapped} {files} {}\n", MADE.load(Relaxed)).as_bytes());
    if name.is_some() || has_grown || is_due(&NEXT_DUMP, now, DUMP) {
        NEXT_DUMP.store(now + DUMP, Relaxed);
        MOST.fetch_max(resident + swapped, Relaxed);
        *number += 1;
        let mut new = String::new();
        let labels = lock(&LABELS);
        for (i, (time, thread, name)) in labels.iter().enumerate().skip(*named) {
            _ = writeln!(new, "N {} {time} {thread} {name}", i + 1);
        }
        *named = labels.len();
        drop(labels);
        _ = file.write_all(new.as_bytes());
        PAUSED.store(true, Relaxed);
        // (those that are in the middle of a block)
        std::thread::sleep(std::time::Duration::from_millis(1));
        _ = dump(file, known, *number, (*started, now), name.unwrap_or("-"));
        PAUSED.store(false, Relaxed);
    }
}

/// A part of the address space: its start and its end.
type Part = (usize, usize);

/// Each run of pages that the process holds, in order: where it starts and ends, and whether it is resident or swapped out.
/// A page that was only read, and is the one page of zeros, isn't among them.
struct Pages(Vec<(usize, usize, bool)>, Cell<usize>);

impl Pages {
    /// PAGEMAP_SCAN, which Linux has since 6.7. It passes over what was never touched, and most of AnTT's mappings is that.
    #[cfg(target_os = "linux")]
    fn new() -> std::io::Result<Pages> {
        use std::os::fd::AsRawFd;
        const SCAN: u64 = 0xc060_6610;
        const PRESENT: u64 = 1 << 3;
        const SWAPPED: u64 = 1 << 4;
        const ZERO: u64 = 1 << 5;
        unsafe extern "C" {
            fn ioctl(file: c_int, request: c_int, ...) -> c_int;
        }
        let file = File::open("/proc/self/pagemap")?;
        let mut found = vec![[0u64; 3]; 1 << 16];
        let (mut all, mut start, end) = (Vec::new(), 0, (1u64 << 47) - PAGE as u64);
        while start < end {
            // size, flags, start, end, where it stopped, regions and how many fit, most pages; categories: inverted, all of, any of, told
            let mut asked =
                [96, 0, start, end, 0, found.as_mut_ptr().expose_provenance() as u64, found.len() as u64, 0, 0, 0, PRESENT | SWAPPED, PRESENT | SWAPPED | ZERO];
            let n = unsafe { ioctl(file.as_raw_fd(), SCAN as c_int, asked.as_mut_ptr()) };
            if n < 0 {
                return Err(std::io::Error::last_os_error());
            }
            let found = &found[..n as usize];
            let kept = found.iter().filter(|it| it[2] & ZERO == 0);
            all.extend(kept.map(|it| (it[0] as usize, it[1] as usize, it[2] & PRESENT != 0)));
            // Linux walks in rounds of 512 runs. Where it says that it stopped is where the last full round did, even if it then
            // went on to the end, so going on from there would find those runs twice.
            let stopped = found.last().map_or(0, |it| it[1]).max(asked[4]);
            if stopped <= start {
                break;
            }
            start = stopped;
        }
        Ok(Pages::listed(all))
    }

    #[cfg(not(target_os = "linux"))]
    fn new() -> std::io::Result<Pages> {
        Ok(Pages::listed(Vec::new()))
    }

    /// Also counts the runs that don't come after the one before, since none may.
    fn listed(all: Vec<(usize, usize, bool)>) -> Pages {
        let wrong = all.windows(2).filter(|it| it[1].0 < it[0].1).count() + all.iter().filter(|it| it.0 >= it.1).count();
        Pages(all, Cell::new(wrong))
    }

    fn of(&self, (start, end): Part) -> (u64, u64) {
        let (mut here, mut away) = (0, 0);
        let first = self.0.partition_point(|it| it.1 <= start);
        for &(from, to, is_here) in self.0[first..].iter().take_while(|it| it.0 < end) {
            let Some(length) = to.min(end).checked_sub(from.max(start)) else {
                // (a profile mustn't end its process)
                self.1.set(self.1.get() + 1);
                continue;
            };
            let count = length.div_ceil(PAGE) as u64;
            *(if is_here { &mut here } else { &mut away }) += count;
        }
        (here, away)
    }
}

/// Takes the sorted `parts` out of `from`, and gives each that lies there and what is left.
fn cut(from: Part, parts: &[(Part, usize)]) -> (Vec<(Part, usize)>, Vec<Part>) {
    let (mut inside, mut left, mut at) = (Vec::new(), Vec::new(), from.0);
    let first = parts.partition_point(|it| it.0.1 <= from.0);
    for &((start, end), which) in parts[first..].iter().take_while(|it| it.0.0 < from.1) {
        let (start, end) = (start.max(at), end.min(from.1));
        if start >= end {
            continue;
        }
        if at < start {
            left.push((at, start));
        }
        inside.push(((start, end), which));
        at = end;
    }
    if at < from.1 {
        left.push((at, from.1));
    }
    (inside, left)
}

const CHUNK: usize = 0;
const STACK: usize = 1;
/// From here on, the number of a noted block.
const BLOCK: usize = 2;

fn number(bytes: &[u8], at: usize) -> usize {
    bytes[at..at + 8].iter().rev().fold(0, |all, &it| all << 8 | it as usize)
}

/// Counts the blocks of the compiler's own heap, if a segment of it starts here: `library/heap/src/{segment,page}.rt` say how
/// one is laid out. For each size of block: pages, bytes of these, blocks that are out, and blocks that were cut.
fn segment(memory: &File, at: usize, sizes: &mut HashMap<usize, [usize; 4]>) -> Option<usize> {
    let mut all = [0u8; 4240];
    memory.read_exact_at(&mut all, at as u64).ok()?;
    let (shift, page_size, pages, used) = (number(&all, 24), number(&all, 32), number(&all, 40), number(&all, 48));
    let is_one = matches!((shift, pages), (16, 32) | (19, 4) | (21, 1)) && page_size == 1 << shift && used <= pages && number(&all, 4224) >= 2097136;
    if !is_one {
        return None;
    }
    let mut free = 0;
    for page in 0..pages {
        let page = &all[128 + 128 * page..][..128];
        let (out, cut, size, room) = (number(page, 24), number(page, 40), number(page, 88), number(page, 96));
        if page[113] != 1 || size == 0 || cut > room || out > cut || size.checked_mul(room).is_none_or(|it| it > 1 << 21) {
            free += page_size;
            continue;
        }
        let to = sizes.entry(size).or_default();
        for (to, more) in to.iter_mut().zip([1, page_size, out, cut]) {
            *to += more;
        }
    }
    Some(free)
}

fn dump(file: &mut File, known: &mut HashSet<u64>, number: u64, (started, began): (u64, u64), name: &str) -> std::io::Result<()> {
    let mut out = String::with_capacity(1 << 20);
    macro_rules! say { ($($it:tt)*) => { _ = writeln!(out, $($it)*) }; }
    say!("D {number} {began} {:x} {name}", trace as fn() -> _ as usize);

    // The noted blocks, by their callers.
    let mut blocks = Vec::<(Part, usize)>::new();
    let mut by_stack = HashMap::<u64, (f64, u64, u64, usize, f64)>::new(); // weight, blocks, pages, of large blocks the bytes, and when they were made
    let mut stacks = Vec::new();
    let mut by_thread = HashMap::<u32, f64>::new();
    let mut by_label = HashMap::<u32, (f64, u64, u64)>::new(); // the weight of small blocks, all blocks, and the pages of the others
    let mut new = String::new();
    for bucket in &TABLE {
        let bucket = lock(bucket);
        let mut node = bucket.0;
        while let Some(it) = unsafe { node.as_ref() } {
            let callers = &it.callers[..it.kept as usize];
            let mut hash = it.depth.min((INNER + OUTER) as u32 + 1) as u64;
            for &at in callers {
                hash = (hash.rotate_left(5) ^ at as u64).wrapping_mul(0x517c_c1b7_2722_0a95);
            }
            let all = by_stack.entry(hash).or_default();
            all.1 += 1;
            all.4 += it.born.saturating_sub(started) as f64;
            if it.is_mapping {
                blocks.push(((it.block, it.block + it.asked.size()), BLOCK + stacks.len()));
                stacks.push((hash, true, it.label));
            } else if it.asked.size() > LARGEST {
                all.3 += it.asked.size();
                // (libc puts its own few bytes before it)
                blocks.push(((it.block & !(PAGE - 1), it.block + it.asked.size()), BLOCK + stacks.len()));
                stacks.push((hash, false, it.label));
            } else {
                all.0 += it.weight;
                by_label.entry(it.label).or_default().0 += it.weight;
            }
            by_label.entry(it.label).or_default().1 += 1;
            *by_thread.entry(it.thread).or_default() += it.weight;
            if known.insert(hash) {
                _ = write!(new, "K {hash:x} {}", it.depth);
                callers.iter().for_each(|at| _ = write!(new, " {at:x}"));
                new.push('\n');
            }
            node = it.next;
        }
    }

    // What all the memory is.
    let mut parts = blocks;
    for i in 0..CHUNK_COUNT.load(Relaxed) {
        let (at, len) = (CHUNKS[i].0.load(Relaxed), CHUNKS[i].1.load(Relaxed));
        if at != 0 {
            parts.push(((at, at + len), CHUNK));
        }
    }
    {
        let mut all = lock(&STACKS);
        all.retain(|it| std::fs::exists(format!("/proc/self/task/{}", it.thread)).unwrap_or(false));
        parts.extend(all.iter().map(|it| ((it.low, it.low + it.size), STACK)));
    }
    parts.sort();
    let pages = Pages::new()?;
    let memory = File::open("/proc/self/mem")?;
    let (mut chunks, mut threads, mut large, mut mapped) = ((0, 0), (0, 0), (0, 0), (0, 0));
    let mut others = HashMap::<String, (u64, u64, u64)>::new();
    let mut own = Vec::new();
    let mut maps = String::new();
    File::open("/proc/self/maps")?.read_to_string(&mut maps)?;
    for line in maps.lines() {
        let words = Vec::from_iter(line.split_whitespace());
        let Some((start, end)) = words[0].split_once('-') else { continue };
        let (Ok(start), Ok(end)) = (usize::from_str_radix(start, 16), usize::from_str_radix(end, 16)) else { continue };
        if let Some(name) = words.get(5) {
            let (here, away) = pages.of((start, end));
            let all = others.entry(name.rsplit('/').next().unwrap_or("?").to_string()).or_default();
            *all = (all.0 + here, all.1 + away, all.2 + (end - start) as u64);
            continue;
        }
        let (inside, left) = cut((start, end), &parts);
        for (part, which) in inside {
            let (here, away) = pages.of(part);
            let to = match which {
                CHUNK => &mut chunks,
                STACK => &mut threads,
                _ => {
                    let (stack, is_mapping, label) = stacks[which - BLOCK];
                    by_label.entry(label).or_default().2 += here + away;
                    by_stack.entry(stack).or_default().2 += here + away;
                    if is_mapping { &mut mapped } else { &mut large }
                }
            };
            *to = (to.0 + here, to.1 + away);
        }
        own.extend(left.into_iter().filter(|_| !words[1].starts_with("---")));
    }

    // What is left without a name is the compiler's own heap, but for a few pages of libc's and of this file's.
    let (mut sizes, mut segments, mut free) = (HashMap::new(), 0, 0);
    let (mut heap, mut rest) = ((0, 0), Vec::new());
    for part in own {
        let mut at = part.0;
        let mut before = part.0;
        while at < part.1 {
            let start = at.next_multiple_of(1 << 21);
            if start >= part.1 {
                break;
            }
            match segment(&memory, start, &mut sizes) {
                Some(it) => {
                    let end = (start + (1 << 21)).min(part.1);
                    (segments, free) = (segments + 1, free + it);
                    let (here, away) = pages.of((start, end));
                    heap = (heap.0 + here, heap.1 + away);
                    if before < start {
                        rest.push((before, start));
                    }
                    before = end;
                    at = end;
                }
                None => at = start + 1,
            }
        }
        if before < part.1 {
            rest.push((before, part.1));
        }
    }
    say!("M chunks {} {}", chunks.0, chunks.1);
    say!("M stacks {} {}", threads.0, threads.1);
    say!("M large {} {}", large.0, large.1);
    say!("M mapped {} {}", mapped.0, mapped.1);
    say!("M segments {} {} {segments} {free}", heap.0, heap.1);
    for (name, (here, away, size)) in others {
        say!("F {name} {here} {away} {size}");
    }
    let mut rest = Vec::from_iter(rest.into_iter().map(|it| (pages.of(it), it)).filter(|it| it.0 != (0, 0)));
    rest.sort_by_key(|it| std::cmp::Reverse(it.0.0 + it.0.1));
    let (here, away) = rest.iter().fold((0, 0), |all, it| (all.0 + it.0.0, all.1 + it.0.1));
    say!("M others {here} {away} {}", rest.len());
    for ((here, away), (start, end)) in rest.iter().take(60) {
        say!("O {start:x} {} {here} {away}", end - start);
    }
    say!("W {} {}", pages.0.len(), pages.1.get());
    for (size, [pages, bytes, used, cut]) in sizes {
        say!("H {size} {pages} {bytes} {used} {cut}");
    }

    // What the allocator has given out, exactly.
    for class in 0..=CLASSES {
        let sum = |of: fn(&Shard) -> &[AtomicI64; CLASSES + 1]| OUT.iter().map(|it| of(it)[class].load(Relaxed)).sum::<i64>();
        let (blocks, bytes) = (sum(|it| &it.blocks), sum(|it| &it.bytes));
        let spans = SPANS.get(class).map_or(0, |it| it.load(Relaxed));
        if blocks != 0 || spans != 0 {
            let size = if class < CLASSES { size_of_class(class) } else { 0 };
            say!("L {size} {blocks} {bytes} {spans}");
        }
    }
    let [pooled, released, spans, extra] = [&POOLED, &RELEASED, &RELEASED_SPANS, &EXTRA].map(|it| it.load(Relaxed));
    say!("P {pooled} {released} {spans} {extra} {}", NOTED.load(Relaxed));
    for (thread, weight) in by_thread {
        say!("T {thread} {weight:.0}");
    }
    for (label, (weight, blocks, pages)) in by_label {
        say!("B {label} {weight:.0} {blocks} {pages}");
    }
    out.push_str(&new);
    for (hash, (weight, blocks, pages, bytes, born)) in by_stack {
        say!("S {hash:x} {weight:.0} {blocks} {pages} {bytes} {:.0}", born / blocks.max(1) as f64);
    }
    let (resident, swapped, files) = held();
    say!("E {number} {} {resident} {swapped} {files}", now());
    file.write_all(out.as_bytes())
}

/// Writes all at once, under this name.
pub fn mark(name: &str) {
    if WANTED.load(Relaxed) != 2 {
        return;
    }
    STATE.with(|state| {
        let was_busy = state.busy.replace(true);
        let mut writer = lock(&WRITER);
        write(&mut writer, Some(name));
        drop(writer);
        state.busy.set(was_busy);
    });
}

/// AnTT's elaborator calls this as a thread begins a declaration.
#[unsafe(no_mangle)]
fn rattled_heap_label(name: &str) {
    if WANTED.load(Relaxed) != 2 {
        return;
    }
    STATE.with(|state| {
        let was_busy = state.busy.replace(true);
        if state.seed.get() == 0 {
            begin(state);
        }
        let mut all = lock(&LABELS);
        all.push((now(), state.thread.get(), name.to_string()));
        state.label.set(all.len() as u32);
        drop(all);
        state.busy.set(was_busy);
    });
}

/// The facade calls this.
#[unsafe(no_mangle)]
fn rattled_heap_mark(name: &str) {
    mark(name);
}
