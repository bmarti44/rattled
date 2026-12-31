// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Reads what `perf record --call-graph dwarf` writes, as `tools/perf/Documentation/perf.data-file-format.txt` and
//! `linux/perf_event.h` have it.

use crate::code::{Memory, number};
use std::collections::HashMap;
use std::fs::File;
use std::os::unix::fs::FileExt;

const MMAP: u64 = 1;
const LOST: u64 = 2;
const LOST_SAMPLES: u64 = 13;
const FORK: u64 = 7;
const SAMPLE: u64 = 9;
const MMAP2: u64 = 10;

/// A piece of a stack, as it was.
pub struct Piece<'a> {
    at: u64,
    bytes: &'a [u8],
}

impl Memory for Piece<'_> {
    fn word(&mut self, at: u64) -> Option<u64> {
        let place = usize::try_from(at.checked_sub(self.at)?).ok()?;
        (place.checked_add(8)? <= self.bytes.len()).then(|| number(self.bytes, place, 8))
    }
}

pub struct Sample<'a> {
    pub nanoseconds: u64,
    pub process: u64,
    pub thread: u64,
    pub in_kernel: bool,
    /// Where the program is loaded, and from what place in its file, if this process runs it.
    pub moved: Option<(u64, u64)>,
    pub ip: u64,
    pub rsp: u64,
    pub rbp: u64,
    /// The kernel's own functions at work, the innermost first.
    pub kernel: Vec<u64>,
    pub memory: Piece<'a>,
}

pub fn kernel_symbols() -> Vec<(u64, String)> {
    let text = std::fs::read_to_string("/proc/kallsyms").unwrap_or_default();
    let mut found = Vec::from_iter(text.lines().filter_map(|line| {
        let mut words = line.split_whitespace();
        let at = u64::from_str_radix(words.next()?, 16).ok()?;
        (matches!(words.next()?, "t" | "T" | "w" | "W") && at != 0).then(|| words.next().map(|name| (at, name.to_owned())))?
    }));
    found.sort();
    found
}

/// Gives how many records perf says that it lost.
pub fn read(path: &str, exe: &str, mut each: impl FnMut(Sample)) -> std::io::Result<u64> {
    let file = File::open(path)?;
    let get = |at: u64, size: usize| {
        let mut bytes = vec![0; size];
        file.read_exact_at(&mut bytes, at).map(|()| bytes)
    };
    let head = get(0, 104)?;
    assert_eq!(&head[..8], b"PERFILE2", "perf's file");
    let n = |i: usize| number(&head, 8 * i, 8);
    let (each_size, attributes, attributes_size, data, data_size) = (n(2), n(3), n(4), n(5), n(6));
    // (perf may add an event of its own, which has no samples)
    let events = get(attributes, attributes_size as usize)?;
    let event = events.chunks_exact(each_size as usize).find(|it| number(it, 24, 8) >> 13 & 1 != 0).expect("samples with stacks");
    let (has, registers) = (number(event, 24, 8), number(event, 80, 8));
    // PERF_TYPE_SOFTWARE and PERF_COUNT_SW_CPU_CLOCK
    assert_eq!((number(event, 0, 4), number(event, 8, 8)), (1, 0), "samples by the processor's clock");
    let is = |bit: u32| has >> bit & 1 != 0;
    // The parts of a sample that have a varying size or that we don't expect.
    assert!(!is(4) && !is(10) && !is(11), "samples of an unknown form: {has:#x}");
    assert!(is(0) && is(1) && is(2) && is(5) && is(12) && is(13), "samples without registers or stacks: {has:#x}");
    let register = |number: u32| (registers >> number & 1 != 0).then(|| (registers & ((1 << number) - 1)).count_ones() as usize);
    let (rbp, rsp, rip) = (register(6).expect("rbp"), register(7).expect("rsp"), register(8).expect("rip"));

    let mut maps = HashMap::<u64, (u64, u64)>::new();
    let mut parents = HashMap::<u64, u64>::new();
    let mut losses = 0;
    // The buffers of the processors come one after another, so first all that says where the program is.
    for round in 0..2 {
        let (mut at, end) = (data, data + data_size);
        let mut buffer = Vec::new();
        let mut from = 0;
        while at < end {
            // (a record has at most 64 KiB)
            if at + 8 > from + buffer.len() as u64 || buffer.len() as u64 - (at - from) < 1 << 16 && from + (buffer.len() as u64) < end {
                from = at;
                buffer = get(from, (end - from).min(1 << 24) as usize)?;
            }
            let record = &buffer[(at - from) as usize..];
            let (kind, size) = (number(record, 0, 4), number(record, 6, 2));
            assert!(size >= 8 && size as usize <= record.len(), "a record of {size} bytes");
            let record = &record[..size as usize];
            // (perf's own records from 64 on can be followed by more than their size says)
            assert!(!matches!(kind, 66 | 71 | 81 | 83), "a record of perf's kind {kind}");
            at += size;
            let n = |at: usize, size: usize| number(record, at, size);
            match kind {
                MMAP | MMAP2 if round == 0 => {
                    let name = &record[if kind == MMAP { 40 } else { 72 }..];
                    if name.split(|&it| it == 0).next() == Some(exe.as_bytes()) {
                        maps.entry(n(8, 4)).or_insert((n(16, 8), n(32, 8)));
                    }
                }
                FORK if round == 0 && n(8, 4) != n(12, 4) => _ = parents.insert(n(8, 4), n(12, 4)),
                LOST if round == 0 => losses += n(16, 8),
                LOST_SAMPLES if round == 0 => losses += n(8, 8),
                SAMPLE if round == 1 => {
                    let mut i = 8;
                    let mut next = |size: usize| {
                        i += size;
                        i - size
                    };
                    if is(16) {
                        next(8);
                    }
                    let ip = n(next(8), 8);
                    let ids = next(8);
                    let time = n(next(8), 8);
                    for bit in [3, 6, 9, 7, 8] {
                        if is(bit) {
                            next(8);
                        }
                    }
                    let count = n(next(8), 8) as usize;
                    let chain = next(8 * count);
                    if n(next(8), 8) == 0 {
                        continue; // a thread of the kernel
                    }
                    let first = next(8 * registers.count_ones() as usize);
                    let size = n(next(8), 8) as usize;
                    let stack = next(size);
                    let held = if size == 0 { 0 } else { n(next(8), 8) as usize };
                    // Marks between the parts of a chain look like the last page.
                    let kernel = (0..count).map(|k| n(chain + 8 * k, 8)).filter(|&it| it >> 63 != 0 && it < u64::MAX - 4095).collect();
                    let process = n(ids, 4);
                    let mut whose = process;
                    while let (None, Some(&parent)) = (maps.get(&whose), parents.get(&whose)) {
                        whose = parent;
                        if whose == process {
                            break;
                        }
                    }
                    each(Sample {
                        nanoseconds: time,
                        process,
                        thread: n(ids + 4, 4),
                        in_kernel: ip >> 63 != 0,
                        moved: maps.get(&whose).copied(),
                        ip: n(first + 8 * rip, 8),
                        rsp: n(first + 8 * rsp, 8),
                        rbp: n(first + 8 * rbp, 8),
                        kernel,
                        memory: Piece { at: n(first + 8 * rsp, 8), bytes: &record[stack..stack + held.min(size)] },
                    });
                }
                _ => {}
            }
        }
    }
    Ok(losses)
}
