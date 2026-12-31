//! Lab tool: gives the frames that a real run sent to one judge, and looks at each answer.
//!
//!   replay run    [--out FILE] [--dump N] < record     every frame in the order in which it was answered
//!   replay stats  < record                              what is in the frames; needs no answer of the judge
//!   replay damage --seed S --every N --per K --out FILE < record
//!                                                       the same as run, and beside it damaged frames and narrow limits
#![allow(deprecated)]
#[cfg(target_os = "linux")]
#[path = "../../../rattle/bootstrap/image/allocator.rs"]
#[allow(warnings)]
mod allocator;
#[cfg(all(target_os = "linux", target_arch = "x86_64"))]
#[path = "../../../rattle/bootstrap/image/memory.rs"]
#[allow(warnings)]
mod memory;
/// The product's own.
#[cfg(target_os = "linux")]
#[global_allocator]
static ALLOCATOR: allocator::Allocator = allocator::Allocator;

mod damage;
mod frame;
#[cfg(target_os = "macos")]
mod prof;
#[cfg(target_os = "linux")]
mod prof {
    // (`perf` does it there)
    pub fn begin(_: i32) {}
    pub fn during(_: bool) {}
    pub fn not_here() {}
    pub fn end(_: &str) {}
}
mod stats;

use std::collections::{BTreeMap, HashMap};
use std::io::{BufReader, BufWriter, Read, Write};
use std::time::Instant;

pub struct Exchange {
    pub door: u32,
    pub room: u64,
    pub took: u64,
    pub frame: Vec<u8>,
    pub stood: bool,
    pub answer: Vec<u8>,
}

pub enum Rec {
    Kernel(u32),
    Door(u32, u32),
    X(Exchange),
}

pub struct Records<R>(pub R);

impl<R: Read> Records<R> {
    fn take<const N: usize>(&mut self) -> [u8; N] {
        let mut b = [0; N];
        self.0.read_exact(&mut b).expect("a whole record");
        b
    }
    fn u32(&mut self) -> u32 {
        u32::from_le_bytes(self.take())
    }
    fn u64(&mut self) -> u64 {
        u64::from_le_bytes(self.take())
    }
    fn bytes(&mut self) -> Vec<u8> {
        let mut b = vec![0; self.u32() as usize];
        self.0.read_exact(&mut b).expect("a whole record");
        b
    }
}

impl<R: Read> Iterator for Records<R> {
    type Item = Rec;
    fn next(&mut self) -> Option<Rec> {
        let mut tag = [0];
        if self.0.read(&mut tag).expect("the record") == 0 {
            return None;
        }
        Some(match tag[0] {
            b'K' => Rec::Kernel(self.u32()),
            b'D' => Rec::Door(self.u32(), self.u32()),
            b'X' => Rec::X(Exchange {
                door: self.u32(),
                room: self.u64(),
                took: self.u64(),
                frame: self.bytes(),
                stood: self.take::<1>()[0] == 1,
                answer: self.bytes(),
            }),
            other => panic!("no record: {other}"),
        })
    }
}

/// Of the process so far: nanoseconds, instructions, cycles; then user and system nanoseconds, and pages that were touched first.
pub fn usage() -> [u64; 6] {
    let mut it = unsafe { std::mem::zeroed::<libc::rusage>() };
    assert_eq!(unsafe { libc::getrusage(libc::RUSAGE_SELF, &mut it) }, 0);
    let ns = |t: libc::timeval| t.tv_sec as u64 * 1_000_000_000 + t.tv_usec as u64 * 1000;
    let (user, system) = (ns(it.ru_utime), ns(it.ru_stime));
    let [all, instructions, cycles] = counted(user + system);
    [all, instructions, cycles, user, system, it.ru_minflt as u64]
}

#[cfg(target_os = "macos")]
fn counted(_: u64) -> [u64; 3] {
    let mut it = unsafe { std::mem::zeroed::<libc::rusage_info_v4>() };
    let got = unsafe { libc::proc_pid_rusage(libc::getpid(), libc::RUSAGE_INFO_V4, (&raw mut it).cast()) };
    assert_eq!(got, 0);
    let mut base = unsafe { std::mem::zeroed::<libc::mach_timebase_info>() };
    unsafe { libc::mach_timebase_info(&mut base) };
    let ns = (it.ri_user_time + it.ri_system_time) as u128 * u128::from(base.numer) / u128::from(base.denom);
    [ns as u64, it.ri_instructions, it.ri_cycles]
}

/// This thread's instructions and cycles outside the system's kernel, where the machine lets one count them. Else 0.
#[cfg(target_os = "linux")]
fn counted(ns: u64) -> [u64; 3] {
    static OPEN: std::sync::OnceLock<[i32; 2]> = std::sync::OnceLock::new();
    let open = OPEN.get_or_init(|| {
        [1u64, 0].map(|what| {
            // (perf_event_attr in its first version: type and size, the event, and that the system's kernel and a hypervisor don't count)
            let mut attr = [0u64; 8];
            (attr[0], attr[1], attr[5]) = (64 << 32, what, 1 << 5 | 1 << 6);
            unsafe { libc::syscall(libc::SYS_perf_event_open, attr.as_ptr(), 0, -1, -1, 0) as i32 }
        })
    });
    let [instructions, cycles] = open.map(|file| {
        let mut n = 0u64;
        let got = unsafe { libc::read(file, (&raw mut n).cast(), 8) };
        if got == 8 { n } else { 0 }
    });
    [ns, instructions, cycles]
}

pub fn stack_address() -> usize {
    let x = 0u8;
    std::ptr::from_ref(&x).addr()
}

/// The floor that leaves so much of this thread's stack.
#[inline(never)]
pub fn floor(room: u64) -> usize {
    if room == u64::MAX { 0 } else { stack_address() - (room as usize).min(STACK - (1 << 22)) }
}

const STACK: usize = 3 << 30;

/// verdict, its text, and of the cost: steps and bytes
pub fn told(answer: &[u8]) -> (u8, String, u64, u64) {
    let Some((&tag, rest)) = answer.split_first() else { return (9, "nothing".into(), 0, 0) };
    if tag > 3 {
        return (9, String::from_utf8_lossy(answer).into_owned(), 0, 0);
    }
    let r = &mut frame::R(rest);
    let said = match tag {
        2 => String::from_utf8(r.bytes().expect("a text")).expect("a text"),
        3 => {
            let kind = r.n().expect("a kind");
            (0..3).for_each(|_| _ = r.n());
            format!("limit {}", ["bytes", "stack", "steps", "toil", "body", "rows", "ids", "memory"][kind as usize])
        }
        0 => "yes".into(),
        _ => "differ".into(),
    };
    let cost: Vec<u64> = (0..4).map(|_| r.n().unwrap_or(0)).collect();
    (tag, said, cost[1], cost[2])
}

pub struct Session {
    pub kernels: HashMap<u32, antt_judge::Kernel>,
    pub doors: HashMap<u32, (u32, antt_judge::Door)>,
}

fn option(args: &[String], name: &str) -> Option<String> {
    args.iter().position(|a| a == name).map(|k| args[k + 1].clone())
}

fn run(args: &[String]) {
    let mut out = option(args, "--out").map(|p| BufWriter::new(std::fs::File::create(p).expect("a file")));
    let dump: usize = option(args, "--dump").map_or(5, |n| n.parse().expect("a number"));
    let first: usize = option(args, "--first").map_or(usize::MAX, |n| n.parse().expect("a number"));
    let prof = option(args, "--prof");
    if prof.is_some() { prof::begin(1000) }
    let mut records = Records(BufReader::with_capacity(1 << 22, std::io::stdin()));
    let mut s = Session { kernels: HashMap::new(), doors: HashMap::new() };
    let (mut told_by, mut classes): (HashMap<u32, frame::Told>, BTreeMap<&'static str, [u64; 7]>) = Default::default();
    let (mut all, mut others, mut spent, mut n) = (0usize, 0usize, [0u64; 6], 0u64);
    let mut said: BTreeMap<String, u64> = BTreeMap::new();
    let mut end = false;
    while !end && all < first {
        let mut batch = Vec::new();
        let mut size = 0;
        while batch.len() < 4096 && size < 1 << 26 {
            match records.next() {
                None => {
                    end = true;
                    break;
                }
                Some(rec) => {
                    if let Rec::X(x) = &rec {
                        size += x.frame.len();
                    }
                    batch.push(rec);
                }
            }
        }
        let mut answers: Vec<(bool, Vec<u8>, u64)> = Vec::with_capacity(batch.len());
        let before = usage();
        prof::during(prof.is_some());
        for rec in &batch {
            match rec {
                Rec::Kernel(k) => _ = s.kernels.insert(*k, antt_judge::Kernel::open()),
                Rec::Door(d, k) => _ = s.doors.insert(*d, (*k, s.kernels[k].connect())),
                Rec::X(x) => {
                    let mut answer = Vec::new();
                    let from = Instant::now();
                    let stands = s.doors.get_mut(&x.door).expect("a door").1.exchange(&x.frame, floor(x.room), &mut answer);
                    answers.push((stands, answer, from.elapsed().as_nanos() as u64));
                }
            }
        }
        prof::during(false);
        let after = usage();
        (0..6).for_each(|k| spent[k] += after[k] - before[k]);
        let xs = batch.iter().filter_map(|r| if let Rec::X(x) = r { Some(x) } else { None });
        for (x, (stands, answer, took)) in xs.zip(&answers) {
            let told = told_by.entry(x.door).or_default();
            let f = frame::parse(told, &x.frame);
            let class = f.as_ref().map_or("not read", frame::class);
            let (_, words, steps, _) = self::told(answer);
            let row = classes.entry(class).or_default();
            let add = [1, *took, x.took, steps, x.frame.len() as u64, answer.len() as u64, 0];
            (0..7).for_each(|k| row[k] += add[k]);
            *said.entry(words).or_default() += 1;
            if *stands != x.stood || *answer != x.answer {
                others += 1;
                if others <= dump {
                    println!("OTHER at {all}: {class}: recorded {:?} now {:?}", self::told(&x.answer), self::told(answer));
                }
            }
            if let Some(out) = &mut out {
                out.write_all(&[u8::from(*stands)]).and_then(|()| out.write_all(&(answer.len() as u32).to_le_bytes())).and_then(|()| out.write_all(answer)).expect("out");
            }
            all += 1;
            n += 1;
        }
    }
    if let Some(to) = &prof { prof::end(to) }
    println!("frames {n}, other than recorded {others}");
    println!("in the exchanges: cpu {:.3} s, instructions {:.3} G, cycles {:.3} G", spent[0] as f64 / 1e9, spent[1] as f64 / 1e9, spent[2] as f64 / 1e9);
    println!("user {:.3} s, system {:.3} s, pages {}", spent[3] as f64 / 1e9, spent[4] as f64 / 1e9, spent[5]);
    println!("when recorded: {:.3} s", classes.values().map(|r| r[2]).sum::<u64>() as f64 / 1e9);
    println!("{:26} {:>9} {:>9} {:>9} {:>8} {:>12} {:>9} {:>9}", "class", "frames", "now s", "then s", "us each", "steps", "MB in", "MB out");
    for (class, r) in &classes {
        println!("{class:26} {:9} {:9.3} {:9.3} {:8.1} {:12} {:9.2} {:9.2}", r[0], r[1] as f64 / 1e9, r[2] as f64 / 1e9, r[1] as f64 / 1e3 / r[0] as f64, r[3], r[4] as f64 / 1e6, r[5] as f64 / 1e6);
    }
    println!("{said:?}");
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    std::panic::set_hook(Box::new(|_| {}));
    let work = move || match args.first().map(String::as_str) {
        Some("run") => run(&args),
        Some("stats") => stats::stats(&args),
        Some("damage") => damage::damage(&args),
        _ => panic!("run, stats or damage"),
    };
    let t = std::thread::Builder::new().stack_size(STACK).spawn(work).expect("a thread");
    prof::not_here();
    if t.join().is_err() {
        eprintln!("the tool itself failed");
        std::process::exit(101);
    }
}
