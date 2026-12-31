// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Who called whom in a program without frame pointers. The code itself tells how far each instruction has moved the stack,
//! which is what `rattle/tools/gdb/callers.py` goes by too. A return address counts only if it follows a call.

use crate::x86::{self, Op, RBP, RIP, RSP};
use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::rc::Rc;

/// Where the return address is, before an instruction.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct Frame {
    /// This far above `rsp`.
    pub down: Option<i64>,
    /// This far above `rbp`.
    pub base: Option<i64>,
    /// The caller's `rbp` is stored this far below it. If it isn't, it is still in the register.
    pub kept: Option<i64>,
    /// This far above `r11`, which says where a large frame ends while a loop touches its pages one by one.
    pub probe: Option<i64>,
}

const ENTRY: Frame = Frame { down: Some(0), base: None, kept: None, probe: None };

fn after(mut it: Frame, op: &Op) -> Frame {
    let Op { map, code, wide, reg, rm, at, imm, .. } = *op;
    let push = |it: &mut Frame| it.down = it.down.map(|down| down + 8);
    if map != 0 {
        return it;
    }
    match code {
        0x50..=0x57 => {
            push(&mut it);
            if rm == RBP && it.kept.is_none() && it.base.is_none() {
                it.kept = it.down;
            }
        }
        0x68 | 0x6a => push(&mut it),
        0xff if reg & 7 == 6 => push(&mut it),
        0x58..=0x5f | 0x8f => {
            let is_kept = it.down.is_some() && it.kept == it.down;
            it.down = it.down.map(|down| down - 8);
            if is_kept {
                it.kept = None;
            }
            if code == 0x58 + RBP && rm == RBP {
                it.base = None;
            }
        }
        0x81 | 0x83 if wide && rm == RSP && at.is_none() => match reg & 7 {
            0 => it.down = it.down.map(|down| down - imm),
            5 => it.down = it.down.map(|down| down + imm),
            7 => {}
            _ => it.down = None,
        },
        0x8d if wide && reg == RSP => {
            it.down = match (rm, at) {
                (RSP, Some(at)) => it.down.map(|down| down - at),
                (RBP, Some(at)) => it.base.map(|base| base - at),
                _ => None,
            }
        }
        0x81 if wide && rm == 11 && at.is_none() && reg & 7 == 5 => it.probe = it.probe.map(|probe| probe + imm),
        0x39 | 0x3b if wide && at.is_none() && matches!((reg, rm), (RSP, 11) | (11, RSP)) && it.probe.is_some() => {
            it.down = it.probe.take(); // after the loop
        }
        0x8d if wide && reg == RBP => {
            it.base = match (rm, at) {
                (RSP, Some(at)) => it.down.map(|down| down - at),
                _ => None,
            }
        }
        0x89 | 0x8b if wide && at.is_none() => {
            let (from, to) = if code == 0x89 { (reg, rm) } else { (rm, reg) };
            match (from, to) {
                (RSP, RBP) => it.base = it.down,
                (RSP, 11) => it.probe = it.down,
                (RBP, RSP) => it.down = it.base,
                (_, RSP) => it.down = None,
                (_, RBP) => it.base = None,
                _ => {}
            }
        }
        0x89 if wide && reg == RBP && rm == RSP && it.kept.is_none() && it.base.is_none() => {
            it.kept = it.down.zip(at).map(|(down, at)| down - at);
        }
        0x8b if wide && reg == RBP => it.base = None,
        0x8b if wide && reg == RSP => it.down = None,
        0xc9 => {
            it.down = it.base.map(|base| base - 8);
            (it.base, it.kept) = (None, None);
        }
        // (a register taken from `rsp`)
        0x29 | 0x2b if wide && at.is_none() && RSP == if code == 0x29 { rm } else { reg } => it.down = None,
        _ => {}
    }
    it
}

/// What one function's code does.
pub struct Shape {
    pub frames: HashMap<u64, Frame>,
    /// By the address after it: the frame at the call, and where it goes unless through a pointer.
    pub calls: HashMap<u64, (Frame, Option<u64>)>,
}

pub struct Function {
    pub start: u64,
    pub end: u64,
    pub name: String,
}

pub struct Code {
    file: Vec<u8>,
    /// Of each part that is loaded: the address, the place in the file, the size, and whether it is code.
    parts: Vec<(u64, u64, u64, bool)>,
    pub functions: Vec<Function>,
    /// All addresses that the code names, since a table of jumps may end where another begins.
    named: Vec<u64>,
    shapes: RefCell<HashMap<usize, Rc<Shape>>>,
}

pub fn number(b: &[u8], at: usize, size: usize) -> u64 {
    let mut all = [0; 8];
    all[..size].copy_from_slice(&b[at..at + size]);
    u64::from_le_bytes(all)
}

pub trait Memory {
    fn word(&mut self, at: u64) -> Option<u64>;
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum End {
    /// Up to what started the thread.
    Root,
    /// To the end of the memory that we have.
    Cut,
    /// The code didn't tell where to go on.
    Lost,
}

/// What starts the program or a thread.
const ROOTS: [&str; 3] = ["_start", "__clone", "_spawn"];

impl Code {
    pub fn new(file: Vec<u8>) -> Code {
        assert_eq!(&file[..5], b"\x7fELF\x02");
        let n = |at, size| number(&file, at, size) as usize;
        let parts = (0..n(56, 2)).map(|i| n(32, 8) + i * n(54, 2)).filter(|&at| n(at, 4) == 1);
        let parts = parts.map(|at| (n(at + 16, 8) as u64, n(at + 8, 8) as u64, n(at + 32, 8) as u64, n(at + 4, 4) & 1 != 0)).collect();
        let section = |i: usize| n(40, 8) + i * n(58, 2);
        let table = (0..n(60, 2)).map(section).find(|&at| n(at + 4, 4) == 2).expect("a table of symbols");
        let names = n(section(n(table + 40, 4)) + 24, 8);
        let (at, size) = (n(table + 24, 8), n(table + 32, 8));
        let mut found = Vec::new();
        let mut ends = HashSet::new();
        for at in (at..at + size).step_by(24) {
            let (kind, home, start) = (n(at + 4, 1) & 15, n(at + 6, 2), n(at + 8, 8) as u64);
            // (nothing, or a function. C's start is the first.)
            if home == 0 || home >= 0xff00 || !matches!(kind, 0 | 2) || n(section(home) + 8, 8) & 4 == 0 {
                continue;
            }
            let name = &file[names + n(at, 4)..];
            let name = String::from_utf8_lossy(&name[..name.iter().position(|&it| it == 0).unwrap()]).into_owned();
            if name.is_empty() || name.starts_with(".L") {
                continue;
            }
            ends.insert(n(section(home) + 16, 8) as u64 + n(section(home) + 32, 8) as u64);
            found.push((start, kind != 2, name));
        }
        found.sort();
        found.dedup_by_key(|it| it.0);
        let mut ends = Vec::from_iter(ends);
        ends.sort();
        let mut functions = Vec::<Function>::new();
        for (start, _, name) in found {
            if let Some(last) = functions.last_mut() {
                last.end = last.end.min(start);
            }
            let end = ends[ends.partition_point(|&end| end <= start).min(ends.len() - 1)];
            functions.push(Function { start, end, name });
        }
        let mut all = Code { file, parts, functions, named: Vec::new(), shapes: RefCell::default() };
        let mut named = Vec::new();
        for function in &all.functions {
            let code = all.bytes(function.start, function.end).unwrap_or(&[]);
            let mut at = 0;
            while at < code.len() {
                let op = x86::decode(&code[at..]);
                at += op.map_or(1, |op| op.len);
                if let Some(Op { map: 0, code: 0x8d, rm: RIP, at: Some(away), .. }) = op {
                    named.push((function.start + at as u64).wrapping_add(away as u64));
                }
            }
        }
        named.sort();
        named.dedup();
        all.named = named;
        all
    }

    /// How far the program has been moved, if the file from `place` on is at `at`.
    pub fn moved(&self, at: u64, place: u64) -> Option<u64> {
        let page = |it: u64| it & !4095;
        let (to, from, ..) = self.parts.iter().find(|&&(_, from, size, _)| page(from) <= place && place < from + size)?;
        Some(at.wrapping_sub(page(*to) + (place - page(*from))))
    }

    pub fn bytes(&self, at: u64, end: u64) -> Option<&[u8]> {
        let (to, from, size, _) = self.parts.iter().find(|it| it.0 <= at && at < it.0 + it.2)?;
        let end = end.min(to + size);
        self.file.get((from + at - to) as usize..(from + end - to) as usize)
    }

    pub fn function(&self, at: u64) -> Option<usize> {
        let i = self.functions.partition_point(|it| it.start <= at).checked_sub(1)?;
        (at < self.functions[i].end).then_some(i)
    }

    pub fn shape(&self, i: usize) -> Rc<Shape> {
        if let Some(shape) = self.shapes.borrow().get(&i) {
            return shape.clone();
        }
        let shape = Rc::new(self.follow(&self.functions[i]));
        self.shapes.borrow_mut().insert(i, shape.clone());
        shape
    }

    /// Goes every way through a function.
    fn follow(&self, function: &Function) -> Shape {
        let &Function { start, end, .. } = function;
        let mut shape = Shape { frames: HashMap::new(), calls: HashMap::new() };
        let Some(code) = self.bytes(start, end) else { return shape };
        let end = start + code.len() as u64;
        // Some calls never return, so what follows one counts only if nothing else leads there. With each place comes the
        // table that its way has last taken the address of.
        let (mut found, mut returns) = (vec![(start, ENTRY, 0)], Vec::new());
        let mut blind = Vec::new(); // the frames at jumps through a register
        let mut sizes = HashMap::new();
        // A table has distances from its own start, and leads into the function.
        let entry = |table: u64, i: u64| {
            let step = self.bytes(table + 4 * i, table + 4 * i + 4)?;
            let to = table.wrapping_add(i32::from_le_bytes(step.try_into().ok()?) as i64 as u64);
            (start <= to && to < end).then_some(to)
        };
        loop {
            while let Some((at, frame, table)) = found.pop().or_else(|| returns.pop()) {
                if at < start || at >= end || shape.frames.contains_key(&at) {
                    continue;
                }
                let Some(op) = x86::decode(&code[(at - start) as usize..]) else { continue };
                shape.frames.insert(at, frame);
                let next = at + op.len as u64;
                sizes.insert(at, op.len as u64);
                let to = next.wrapping_add(op.imm as u64);
                match (op.map, op.code) {
                    (0, 0xe8) => {
                        shape.calls.insert(next, (frame, Some(to)));
                        returns.push((next, frame, table));
                    }
                    (0, 0xff) if op.reg & 7 == 2 => {
                        shape.calls.insert(next, (frame, None));
                        returns.push((next, frame, table));
                    }
                    (0, 0xe9 | 0xeb) => found.push((to, frame, table)),
                    // (one through memory goes on in another function)
                    (0, 0xff) if op.reg & 7 == 4 && op.at.is_some() => {}
                    (0, 0xff) if op.reg & 7 == 4 => {
                        blind.push(frame);
                        let end = self.named.get(self.named.partition_point(|&it| it <= table)).map_or(4096, |end| (end - table) / 4);
                        found.extend((0..end.min(4096)).map_while(|i| entry(table, i)).map(|to| (to, frame, 0)));
                    }
                    (0, 0xc2 | 0xc3 | 0xf4 | 0xcc) | (1, 0x0b) => {}
                    (0, 0x70..=0x7f) | (1, 0x80..=0x8f) => found.extend([(to, frame, table), (next, frame, table)]),
                    (0, 0x8d) if op.rm == RIP => {
                        let place = next.wrapping_add(op.at.unwrap_or(0) as u64);
                        found.push((next, after(frame, &op), if entry(place, 0).is_some() { place } else { table }));
                    }
                    _ => found.push((next, after(frame, &op), table)),
                }
            }
            let Some(&frame) = blind.last() else { return shape };
            {
                // What is still not reached: the first such place.
                let mut at = start;
                while at < end {
                    match sizes.get(&at) {
                        Some(size) => at += size,
                        None if matches!(code[(at - start) as usize], 0xcc | 0x90) => at += 1,
                        None => break,
                    }
                }
                if at >= end || x86::decode(&code[(at - start) as usize..]).is_none() {
                    return shape;
                }
                found.push((at, frame, 0));
            }
        }
    }

    /// The function whose call returns to this address, the frame there, and what it calls.
    fn call(&self, back: u64) -> Option<(usize, Frame, Option<u64>)> {
        let i = self.function(back.checked_sub(1)?)?;
        let &(frame, to) = self.shape(i).calls.get(&back)?;
        Some((i, frame, to))
    }

    /// The functions from the one at `ip` up. All addresses are those in the file, but for the stack's.
    pub fn walk(&self, moved: u64, ip: u64, mut rsp: u64, mut rbp: Option<u64>, memory: &mut impl Memory, out: &mut Vec<usize>, lost: &mut HashMap<usize, u64>) -> End {
        let place = ip.wrapping_sub(moved);
        let mut now = self.function(place).map(|i| (i, self.shape(i).frames.get(&place).copied()));
        loop {
            if let Some((i, _)) = now {
                out.push(i);
                if ROOTS.contains(&&*self.functions[i].name) {
                    return End::Root;
                }
            }
            if out.len() > 100_000 {
                return End::Lost;
            }
            let mut sure = None;
            if let Some((_, Some(frame))) = now {
                let at = match (frame.down, frame.base, rbp) {
                    (Some(down), ..) => Some(rsp.wrapping_add(down as u64)),
                    (None, Some(base), Some(rbp)) => Some(rbp.wrapping_add(base as u64)),
                    _ => None,
                };
                if let Some(at) = at {
                    let Some(back) = memory.word(at) else { return End::Cut };
                    if back == 0 {
                        return End::Root;
                    }
                    if let Some(call) = self.call(back.wrapping_sub(moved)) {
                        if let Some(kept) = frame.kept {
                            rbp = memory.word(at.wrapping_sub(kept as u64));
                        }
                        sure = Some((at, call));
                    }
                }
            }
            // Where the code doesn't tell: the next word that a call of this very function would have left, or for foreign code any call.
            let (at, (caller, frame, _)) = match sure {
                Some(found) => found,
                None => {
                    *lost.entry(now.map_or(usize::MAX, |it| it.0)).or_default() += 1;
                    let start = now.map(|(i, _)| self.functions[i].start);
                    let mut found = None;
                    for at in (0..if start.is_some() { 1024 } else { 64 }).map(|i| (rsp & !7) + 8 * i) {
                        let Some(word) = memory.word(at) else { break };
                        if let Some(call) = self.call(word.wrapping_sub(moved)) {
                            if start.is_none() || call.2 == start {
                                found = Some((at, call));
                                break;
                            }
                        }
                    }
                    let Some(found) = found else { return End::Lost };
                    rbp = None;
                    found
                }
            };
            rsp = at + 8;
            now = Some((caller, Some(frame)));
        }
    }
}
