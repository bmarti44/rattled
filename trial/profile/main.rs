// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Call stacks of a program without frame pointers or tables for its frames, by what its code does to the stack.
//!
//!     walk stacks EXE PERF_DATA OUT        of each sample of `perf record --call-graph dwarf`
//!     walk watch EXE OUT [MILLISECONDS]    of each thread of EXE that waits, by the clock, until OUT.stop is there
//!     walk spin SECONDS                    a program to try both on
//!
//! OUT.frames names the functions. OUT.nodes has the tree of all stacks, a line for a node with its parent's number and its
//! function's, and the first line is node 1. In OUT.samples each line is a sample: milliseconds, process, thread, what the
//! thread did, the innermost node, and whether the stack leads to what started the thread.

mod code;
mod perf;
mod x86;

use code::{Code, End, Memory};
use std::collections::HashMap;
use std::fs::{self, File};
use std::io::{BufWriter, Write};
use std::os::unix::fs::FileExt;
use std::time::{Duration, Instant};

#[derive(Default)]
struct Tree {
    names: Vec<String>,
    by_name: HashMap<String, u32>,
    nodes: Vec<(u32, u32)>,
    by_node: HashMap<(u32, u32), u32>,
}

impl Tree {
    fn name(&mut self, name: &str) -> u32 {
        if let Some(&it) = self.by_name.get(name) {
            return it;
        }
        self.names.push(name.to_owned());
        self.by_name.insert(name.to_owned(), self.names.len() as u32 - 1);
        self.names.len() as u32 - 1
    }

    fn node(&mut self, parent: u32, name: u32) -> u32 {
        *self.by_node.entry((parent, name)).or_insert_with(|| {
            self.nodes.push((parent, name));
            self.nodes.len() as u32
        })
    }

    fn save(&self, out: &str) -> std::io::Result<()> {
        let mut to = BufWriter::new(File::create(format!("{out}.frames"))?);
        self.names.iter().try_for_each(|name| writeln!(to, "{name}"))?;
        to.flush()?;
        let mut to = BufWriter::new(File::create(format!("{out}.nodes"))?);
        self.nodes.iter().try_for_each(|(parent, name)| writeln!(to, "{parent}\t{name}"))?;
        to.flush()
    }
}

fn say(code: &Code, ends: &HashMap<&str, u64>, lost: HashMap<usize, u64>) {
    println!("stacks: {ends:?}");
    let mut lost = Vec::from_iter(lost);
    lost.sort_by_key(|it| std::cmp::Reverse(it.1));
    for (i, n) in lost.iter().take(12) {
        println!("  not told by the code {n:7} {}", code.functions.get(*i).map_or("no function of the program", |it| &it.name));
    }
}

fn end(end: End) -> &'static str {
    match end {
        End::Root => "whole",
        End::Cut => "cut",
        End::Lost => "lost",
    }
}

fn stacks(exe: &str, data: &str, out: &str) -> std::io::Result<()> {
    let code = Code::new(fs::read(exe)?);
    let kernel = perf::kernel_symbols();
    let (mut tree, mut ends, mut lost) = (Tree::default(), HashMap::new(), HashMap::new());
    let mut hot = HashMap::<u64, u64>::new();
    let mut to = BufWriter::new(File::create(format!("{out}.samples"))?);
    let exe = fs::canonicalize(exe)?;
    let mut others = 0u64;
    let mut result = Ok(());
    let losses = perf::read(data, &exe.to_string_lossy(), |sample| {
        let Some(moved) = sample.moved.and_then(|(at, place)| code.moved(at, place)) else {
            others += 1;
            return;
        };
        let mut found = Vec::new();
        let mut memory = sample.memory;
        let end = end(code.walk(moved, sample.ip, sample.rsp, Some(sample.rbp), &mut memory, &mut found, &mut lost));
        *ends.entry(end).or_default() += 1;
        *hot.entry(sample.ip.wrapping_sub(moved)).or_default() += 1;
        let mut node = 0;
        for &i in found.iter().rev() {
            let name = tree.name(&code.functions[i].name);
            node = tree.node(node, name);
        }
        for &at in sample.kernel.iter().rev() {
            let i = kernel.partition_point(|it| it.0 <= at);
            let name = tree.name(&format!("[k] {}", i.checked_sub(1).map_or("?", |i| &kernel[i].1)));
            node = tree.node(node, name);
        }
        let doing = if sample.in_kernel { "k" } else { "u" };
        result = writeln!(to, "{}\t{}\t{}\t{doing}\t{node}\t{end}", sample.nanoseconds / 1_000_000, sample.process, sample.thread);
    })?;
    result?;
    to.flush()?;
    tree.save(out)?;
    // The places in the code with the most samples.
    let mut hot = Vec::from_iter(hot);
    hot.sort_by_key(|&(at, n)| (std::cmp::Reverse(n), at));
    let mut to = BufWriter::new(File::create(format!("{out}.places"))?);
    for (at, n) in hot.iter().take(3000) {
        if let Some(i) = code.function(*at) {
            writeln!(to, "{n}\t{:#x}\t{}", at - code.functions[i].start, code.functions[i].name)?;
        }
    }
    to.flush()?;
    println!("samples of other programs: {others}, records lost: {losses}");
    say(&code, &ends, lost);
    Ok(())
}

/// The memory of a process, a piece at a time.
struct Live {
    file: File,
    at: u64,
    piece: Vec<u8>,
}

impl Memory for Live {
    fn word(&mut self, at: u64) -> Option<u64> {
        if at < self.at || at.checked_add(8)? > self.at + self.piece.len() as u64 {
            self.at = at & !4095;
            self.piece.resize(1 << 16, 0);
            // (to the end of what is mapped)
            let mut size = 1 << 16;
            while self.file.read_exact_at(&mut self.piece[..size], self.at).is_err() {
                size /= 2;
                if size < 4096 {
                    self.piece.clear();
                    return None;
                }
            }
            self.piece.truncate(size);
        }
        Some(code::number(&self.piece, (at - self.at) as usize, 8))
    }
}

fn numbers(path: &str) -> impl Iterator<Item = u64> {
    let all = fs::read_dir(path).into_iter().flatten().flatten();
    all.filter_map(|it| it.file_name().to_str()?.parse().ok())
}

fn watch(exe: &str, out: &str, every: u64) -> std::io::Result<()> {
    let code = Code::new(fs::read(exe)?);
    let exe = fs::canonicalize(exe)?;
    let (mut tree, mut ends, mut lost) = (Tree::default(), HashMap::new(), HashMap::new());
    let mut to = BufWriter::new(File::create(format!("{out}.samples"))?);
    let mut clock = BufWriter::new(File::create(format!("{out}.threads"))?);
    let mut processes = HashMap::<u64, u64>::new();
    let (began, stop) = (Instant::now(), format!("{out}.stop"));
    let me = std::process::id() as u64;
    for tick in 0u64.. {
        let due = Duration::from_millis(tick * every);
        std::thread::sleep(due.saturating_sub(began.elapsed()));
        // (perf's clock, so that both can be laid side by side)
        let now = fs::read_to_string("/proc/uptime")?.split(' ').next().unwrap().parse::<f64>().map_or(0, |it| (it * 1000.0) as u64);
        if tick % 20 == 0 {
            if fs::exists(&stop)? {
                break;
            }
            for process in numbers("/proc").filter(|&it| it != me) {
                if processes.contains_key(&process) || fs::read_link(format!("/proc/{process}/exe")).ok().as_ref() != Some(&exe) {
                    continue;
                }
                let maps = fs::read_to_string(format!("/proc/{process}/maps")).unwrap_or_default();
                let mut maps = maps.lines().filter(|line| line.ends_with(&*exe.to_string_lossy()));
                let moved = maps.find_map(|line| {
                    let mut words = line.split_whitespace();
                    let at = u64::from_str_radix(words.next()?.split('-').next()?, 16).ok()?;
                    code.moved(at, u64::from_str_radix(words.nth(1)?, 16).ok()?)
                });
                processes.extend(moved.map(|moved| (process, moved)));
            }
        }
        processes.retain(|process, &mut moved| {
            let folder = format!("/proc/{process}/task");
            for thread in numbers(&folder) {
                let Ok(call) = fs::read_to_string(format!("{folder}/{thread}/syscall")) else { continue };
                if tick % 20 == 0 {
                    let times = fs::read_to_string(format!("{folder}/{thread}/schedstat")).unwrap_or_default();
                    _ = writeln!(clock, "{now}\t{process}\t{thread}\t{}", times.trim());
                }
                let words = Vec::from_iter(call.split_whitespace());
                let word = |i: usize| words.get(i).and_then(|it| u64::from_str_radix(it.trim_start_matches("0x"), 16).ok()).unwrap_or(0);
                // A thread in a system call has that, six arguments, its stack and its place. One that waits for memory has no call.
                let (stack, place) = match words.len() {
                    9 => (word(7), word(8)),
                    3 => (word(1), word(2)),
                    _ => (0, 0),
                };
                if place == 0 {
                    _ = writeln!(to, "{now}\t{process}\t{thread}\t{}\t0\t-", words.first().unwrap_or(&"?"));
                    continue;
                }
                let mut node = 0;
                let mut kind = "lost";
                if let Ok(file) = File::open(format!("{folder}/{thread}/mem")) {
                    let mut memory = Live { file, at: 0, piece: Vec::new() };
                    let mut found = Vec::new();
                    kind = end(code.walk(moved, place, stack, None, &mut memory, &mut found, &mut lost));
                    *ends.entry(kind).or_default() += 1;
                    for &i in found.iter().rev() {
                        let name = tree.name(&code.functions[i].name);
                        node = tree.node(node, name);
                    }
                }
                _ = writeln!(to, "{now}\t{process}\t{thread}\t{}:{:x}\t{node}\t{kind}", words[0], if words.len() == 9 { word(1) } else { 0 });
            }
            fs::exists(&folder).unwrap_or(false)
        });
    }
    to.flush()?;
    clock.flush()?;
    tree.save(out)?;
    say(&code, &ends, lost);
    Ok(())
}

#[inline(never)]
fn burn(depth: u32, until: Instant) -> u64 {
    let mut room = [depth as u64; 37];
    if depth > 0 {
        room[depth as usize % 37] = burn(depth - 1, until);
    }
    let mut n = 0u64;
    while depth == 0 && Instant::now() < until {
        n = (0..1000).fold(n, |n, i| std::hint::black_box(n.wrapping_mul(31) ^ i));
    }
    std::hint::black_box(&room).iter().fold(n, |n, it| n ^ it)
}

#[inline(never)]
fn rest(depth: u32, lock: &std::sync::Mutex<u64>) -> u64 {
    let mut room = [depth as u64; 21];
    room[depth as usize % 21] = if depth > 0 { rest(depth - 1, lock) } else { *lock.lock().unwrap() };
    std::hint::black_box(&room).iter().sum()
}

fn main() -> std::io::Result<()> {
    let args = Vec::from_iter(std::env::args().skip(1));
    match &*Vec::from_iter(args.iter().map(|it| &**it)) {
        ["stacks", exe, data, out] => stacks(exe, data, out),
        ["watch", exe, out] => watch(exe, out, 50),
        ["watch", exe, out, every] => watch(exe, out, every.parse().expect("milliseconds")),
        ["spin", seconds] => {
            let until = Instant::now() + Duration::from_secs(seconds.parse().expect("seconds"));
            let lock = std::sync::Mutex::new(0);
            let held = lock.lock().unwrap();
            std::thread::scope(|scope| {
                scope.spawn(|| println!("{}", rest(40, &lock)));
                println!("{}", burn(40, until));
                drop(held);
            });
            Ok(())
        }
        _ => {
            eprintln!("walk stacks EXE PERF_DATA OUT | walk watch EXE OUT [MILLISECONDS] | walk spin SECONDS");
            std::process::exit(2)
        }
    }
}
