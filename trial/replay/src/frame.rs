//! The frames of docs/kernel/wire.md as data that can be changed and written again. Written apart from the judge's own
//! reader (load.rs `skim` gives the same grammar), so that both arms get the same bytes whatever they contain.
use std::collections::HashMap;

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub enum Op {
    /// a number
    N(u64),
    /// a rank
    W(u128),
    /// a child, by its number among the nodes
    C(u32),
    /// a root, by the same
    R(u32),
    /// a name and a level, by their numbers at the door
    S(u32),
    L(u32),
    /// bytes with their length
    B(Vec<u8>),
}
use Op::*;

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct Node {
    pub tag: u8,
    pub ops: Vec<Op>,
}

#[derive(Clone, Debug)]
pub struct Part {
    pub tag: u8,
    pub head: Vec<Op>,
    pub nodes: Option<Vec<Node>>,
    pub tail: Vec<Op>,
}

#[derive(Clone, Debug)]
pub struct Frame {
    pub steps: u64,
    pub bytes: u64,
    pub parts: Vec<Part>,
}

pub type LevelW = (u64, Vec<(u64, u64)>);

/// What a door has been told.
#[derive(Default, Clone)]
pub struct Told {
    pub names: Vec<Vec<u8>>,
    pub levels: Vec<LevelW>,
}

pub struct R<'a>(pub &'a [u8]);
type Res<T> = Option<T>;

impl<'a> R<'a> {
    pub fn u8(&mut self) -> Res<u8> {
        let (&b, rest) = self.0.split_first()?;
        self.0 = rest;
        Some(b)
    }
    pub fn wide(&mut self) -> Res<u128> {
        let mut v = 0;
        for shift in (0..128).step_by(7) {
            let b = self.u8()?;
            v |= u128::from(b & 127) << shift;
            if b < 128 {
                return Some(v);
            }
        }
        None
    }
    pub fn n(&mut self) -> Res<u64> {
        self.wide()?.try_into().ok()
    }
    pub fn bytes(&mut self) -> Res<Vec<u8>> {
        let n = self.n()? as usize;
        let (it, rest) = self.0.split_at_checked(n)?;
        self.0 = rest;
        Some(it.to_vec())
    }
}

fn level(r: &mut R) -> Res<LevelW> {
    let (n, k) = (r.n()?, r.n()?);
    let mut all = Vec::new();
    for _ in 0..k {
        all.push((r.n()?, r.n()?));
    }
    Some((n, all))
}

fn name_at(told: &mut Told, r: &mut R) -> Res<Op> {
    let at = r.n()? as usize;
    if at == told.names.len() {
        told.names.push(r.bytes()?);
    }
    (at < told.names.len()).then_some(S(at as u32))
}

fn level_at(told: &mut Told, r: &mut R) -> Res<Op> {
    let at = r.n()? as usize;
    if at == told.levels.len() {
        told.levels.push(level(r)?);
    }
    (at < told.levels.len()).then_some(L(at as u32))
}

fn node(told: &mut Told, r: &mut R, i: u32) -> Res<Node> {
    let tag = r.u8()?;
    let mut ops = Vec::new();
    fn kids(r: &mut R, ops: &mut Vec<Op>, i: u32, n: u64) -> Res<()> {
        for _ in 0..n {
            let back = u32::try_from(r.n()?).ok()?;
            ops.push(C(i.checked_sub(back).filter(|&k| k < i)?));
        }
        Some(())
    }
    match tag {
        0 | 49 => ops.push(N(r.n()?)),
        4 => ops.push(level_at(told, r)?),
        1 | 15 | 11 | 13 | 14 => {
            for _ in 0..if matches!(tag, 1 | 15) { 1 } else { 2 } {
                ops.push(N(r.n()?));
            }
            let n = r.n()?;
            ops.push(N(n));
            for _ in 0..n {
                ops.push(level_at(told, r)?);
            }
        }
        12 => {
            ops.extend([N(r.n()?), N(r.n()?)]);
            let n = r.n()?;
            ops.push(N(n));
            kids(r, &mut ops, i, n)?;
        }
        2 | 5 | 6 | 27 | 28 | 29 | 31 | 33 => {
            ops.push(name_at(told, r)?);
            kids(r, &mut ops, i, match tag { 2 => 3, 5 => 2, _ => 1 })?;
        }
        30 | 3 | 7 | 20 | 21 | 22 | 32 => kids(r, &mut ops, i, 2)?,
        25 | 36 | 37 => kids(r, &mut ops, i, 1)?,
        35 => kids(r, &mut ops, i, 3)?,
        39 | 40 | 43 => kids(r, &mut ops, i, 4)?,
        8 | 9 => {
            let n = r.n()?;
            ops.push(N(n));
            for _ in 0..n {
                ops.push(name_at(told, r)?);
                kids(r, &mut ops, i, 1)?;
            }
        }
        10 => {
            kids(r, &mut ops, i, 1)?;
            ops.push(name_at(told, r)?);
        }
        34 | 38 | 41 | 42 | 44 | 45 | 46 | 47 | 50 => {
            let n = r.n()?;
            ops.push(N(n));
            kids(r, &mut ops, i, n)?;
        }
        16 | 17 | 18 | 19 | 23 | 24 | 26 => {}
        48 => ops.extend([B(r.bytes()?), B(r.bytes()?)]),
        53 => ops.extend([N(r.n()?), N(r.n()?)]),
        _ => return None,
    }
    Some(Node { tag, ops })
}

fn list(r: &mut R, ops: &mut Vec<Op>, mut one: impl FnMut(&mut R, &mut Vec<Op>) -> Res<()>) -> Res<()> {
    let n = r.n()?;
    ops.push(N(n));
    (0..n).try_for_each(|_| one(r, ops))
}
fn text(r: &mut R, ops: &mut Vec<Op>) -> Res<()> {
    ops.push(B(r.bytes()?));
    Some(())
}
fn root(r: &mut R, ops: &mut Vec<Op>) -> Res<()> {
    ops.push(Op::R(u32::try_from(r.n()?).ok()?));
    Some(())
}
fn number(r: &mut R, ops: &mut Vec<Op>) -> Res<()> {
    ops.push(N(r.n()?));
    Some(())
}
fn tele(r: &mut R, ops: &mut Vec<Op>) -> Res<()> {
    list(r, ops, |r, ops| {
        text(r, ops)?;
        root(r, ops)
    })
}
fn written_level(r: &mut R, ops: &mut Vec<Op>) -> Res<()> {
    number(r, ops)?;
    list(r, ops, |r, ops| {
        number(r, ops)?;
        number(r, ops)
    })
}

pub fn parse(told: &mut Told, bytes: &[u8]) -> Res<Frame> {
    let r = &mut R(bytes);
    let mut frame = Frame { steps: r.n()?, bytes: r.n()?, parts: Vec::new() };
    while !r.0.is_empty() {
        let tag = r.u8()?;
        let (mut head, mut tail) = (Vec::new(), Vec::new());
        match tag {
            0 => {
                number(r, &mut head)?;
                text(r, &mut head)?;
            }
            6 => {
                text(r, &mut head)?;
                number(r, &mut head)?;
            }
            7 => {
                text(r, &mut head)?;
                number(r, &mut head)?;
                number(r, &mut head)?;
            }
            8 | 1..=4 | 9 | 17..=20 => number(r, &mut head)?,
            5 => {}
            _ => return None,
        }
        let mut nodes = None;
        if !matches!(tag, 0 | 6..=8) {
            let n = r.n()?;
            let mut all = Vec::new();
            for i in 0..n {
                all.push(node(told, r, i as u32)?);
            }
            nodes = Some(all);
        }
        let t = &mut tail;
        match tag % 16 {
            1 => {
                list(r, t, text)?;
                t.push(W(r.wide()?));
                let kind = r.u8()?;
                t.push(N(kind.into()));
                root(r, t)?;
                if kind == 0 {
                    root(r, t)?;
                }
            }
            2 => {
                list(r, t, text)?;
                written_level(r, t)?;
                tele(r, t)?;
                list(r, t, tele)?;
                list(r, t, |r, t| {
                    list(r, t, |r, t| {
                        let kind = r.u8()?;
                        t.push(N(kind.into()));
                        text(r, t)?;
                        if kind == 0 {
                            return root(r, t);
                        }
                        tele(r, t)?;
                        number(r, t)?;
                        list(r, t, root)
                    })?;
                    number(r, t)?;
                    list(r, t, root)?;
                    list(r, t, text)?;
                    list(r, t, root)
                })?;
            }
            3 => {
                list(r, t, text)?;
                written_level(r, t)?;
                tele(r, t)?;
                tele(r, t)?;
            }
            4 | 9 => root(r, t)?,
            5 => {
                list(r, t, number)?;
                list(r, t, text)?;
                let kind = r.u8()?;
                t.push(N(kind.into()));
                root(r, t)?;
                root(r, t)?;
                if kind == 2 {
                    root(r, t)?;
                }
            }
            _ => {}
        }
        frame.parts.push(Part { tag, head, nodes, tail });
    }
    Some(frame)
}

pub fn put(out: &mut Vec<u8>, mut n: u128) {
    while n >= 128 {
        out.push(n as u8 | 128);
        n >>= 7;
    }
    out.push(n as u8);
}

/// Writes for a door that has been told `known` names and levels: with an empty one the frame stands alone.
pub struct Writer<'a> {
    pub told: &'a Told,
    pub names: HashMap<u32, u32>,
    pub levels: HashMap<u32, u32>,
}

impl<'a> Writer<'a> {
    pub fn alone(told: &'a Told) -> Self {
        Writer { told, names: HashMap::new(), levels: HashMap::new() }
    }
    fn op(&mut self, out: &mut Vec<u8>, op: &Op, i: u32) {
        match op {
            N(n) => put(out, (*n).into()),
            W(n) => put(out, *n),
            C(k) => put(out, i.wrapping_sub(*k).into()),
            Op::R(k) => put(out, (*k).into()),
            B(b) => {
                put(out, b.len() as u128);
                out.extend(b);
            }
            S(k) => {
                let next = self.names.len() as u32;
                let at = *self.names.entry(*k).or_insert(next);
                put(out, at.into());
                if at == next {
                    let b = &self.told.names[*k as usize];
                    put(out, b.len() as u128);
                    out.extend(b);
                }
            }
            L(k) => {
                let next = self.levels.len() as u32;
                let at = *self.levels.entry(*k).or_insert(next);
                put(out, at.into());
                if at == next {
                    let (n, all) = &self.told.levels[*k as usize];
                    put(out, (*n).into());
                    put(out, all.len() as u128);
                    for (a, b) in all {
                        put(out, (*a).into());
                        put(out, (*b).into());
                    }
                }
            }
        }
    }
    pub fn frame(&mut self, f: &Frame) -> Vec<u8> {
        let mut out = Vec::new();
        put(&mut out, f.steps.into());
        put(&mut out, f.bytes.into());
        for p in &f.parts {
            out.push(p.tag);
            p.head.iter().for_each(|op| self.op(&mut out, op, 0));
            if let Some(nodes) = &p.nodes {
                put(&mut out, nodes.len() as u128);
                for (node, i) in nodes.iter().zip(0..) {
                    out.push(node.tag);
                    node.ops.iter().for_each(|op| self.op(&mut out, op, i));
                }
            }
            p.tail.iter().for_each(|op| self.op(&mut out, op, 0));
        }
        out
    }
}

/// The kind of a frame: what is in it.
pub fn class(f: &Frame) -> &'static str {
    let Some(p) = f.parts.first() else { return "empty" };
    let kind = |at: usize| match p.tail.get(at) {
        Some(N(k)) => *k,
        _ => 99,
    };
    let after = |t: &[Op]| match t.first() {
        Some(N(n)) => 1 + *n as usize,
        _ => 0,
    };
    match p.tag {
        1 => match kind(after(&p.tail) + 1) {
            0 => "def, type and body",
            1 => "def, axiom",
            2 => "def, seal",
            3 => "def, symbol",
            4 => "def, body to come",
            5 => "def, holder's statement",
            _ => "def ?",
        },
        2 => "data",
        3 => "record",
        4 => "gift of a body",
        9 => "body beside (9)",
        5 => {
            let a = after(&p.tail);
            let b = a + after(&p.tail[a..]);
            match kind(b) {
                0 => "judge ty tm",
                1 => "judge a = b as types",
                2 => "judge a = b : ty",
                3 => "judge ty tm (3)",
                _ => "judge ?",
            }
        }
        6 => "bind sort",
        7 => "bind op",
        8 => "no body comes",
        _ => "on trust",
    }
}
