//! Damaged frames and narrow limits. Each case goes to a door of its own, so that it changes nothing for the frames that follow,
//! and a definition gets an id that no frame uses. What is asked depends on the seed and the record alone, never on an answer
//! but that the limits come from the RECORDED cost, so every arm is asked the same.
use crate::frame::{self, Frame, Node, Op, Part, Told, Writer};
use crate::{Exchange, Rec, Records, Session, floor, option, told};
use std::collections::{BTreeMap, HashMap};
use std::io::{BufReader, BufWriter, Write};

struct Dice(u64);
impl Dice {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let z = (self.0 ^ self.0 >> 30).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        let z = (z ^ z >> 27).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ z >> 31
    }
    fn below(&mut self, n: usize) -> usize {
        (self.next() % n.max(1) as u64) as usize
    }
    fn one<'a, T>(&mut self, all: &'a [T]) -> Option<&'a T> {
        (!all.is_empty()).then(|| &all[self.below(all.len())])
    }
}

const HOW: [&str; 17] = [
    "variable: a neighbour", "variable: any near", "universe: another level", "application: arguments swapped",
    "children of one node swapped", "definition: another", "constructor: another", "label: another", "child: another of its form",
    "child: any earlier", "literal: another", "eliminator or data: another sort or id", "binder's form: another", "record: two fields swapped",
    "root: another node", "face or system: ends or sides changed", "level list: another level",
];

/// The nodes that the roots reach.
fn reached(p: &Part) -> Vec<bool> {
    let nodes = p.nodes.as_deref().unwrap_or(&[]);
    let mut on = vec![false; nodes.len()];
    p.tail.iter().for_each(|op| if let Op::R(k) = op { if let Some(it) = on.get_mut(*k as usize) { *it = true } });
    for i in (0..nodes.len()).rev() {
        if on[i] {
            nodes[i].ops.iter().for_each(|op| if let Op::C(k) = op { on[*k as usize] = true });
        }
    }
    on
}

struct Known {
    /// ids of definitions by how many levels they take
    defs: HashMap<u64, Vec<u64>>,
}

fn harm(p: &mut Part, told: &Told, known: &Known, how: usize, d: &mut Dice) -> Option<()> {
    let on = reached(p);
    let nodes = p.nodes.as_mut()?;
    let of = |want: &dyn Fn(&Node) -> bool| -> Vec<usize> { (0..nodes.len()).filter(|&i| on[i] && want(&nodes[i])).collect() };
    let kids = |n: &Node| n.ops.iter().filter(|op| matches!(op, Op::C(_))).count();
    match how {
        0 | 1 => {
            let i = *d.one(&of(&|n| n.tag == 0))?;
            let Op::N(ix) = nodes[i].ops[0] else { return None };
            let new = if how == 0 { if d.below(2) == 0 { ix + 1 } else { ix.checked_sub(1)? } } else { d.below(ix as usize + 6) as u64 };
            (new != ix).then(|| nodes[i].ops[0] = Op::N(new))
        }
        2 => {
            let i = *d.one(&of(&|n| n.tag == 4))?;
            let Op::L(l) = nodes[i].ops[0] else { return None };
            let new = d.below(told.levels.len()) as u32;
            (new != l && told.levels[new as usize] != told.levels[l as usize]).then(|| nodes[i].ops[0] = Op::L(new))
        }
        3 => {
            // f a b becomes f b a
            let i = *d.one(&of(&|n| n.tag == 7 && matches!(n.ops[0], Op::C(k) if nodes[k as usize].tag == 7)))?;
            let Op::C(inner) = nodes[i].ops[0] else { return None };
            let (a, b) = (nodes[inner as usize].ops[1].clone(), nodes[i].ops[1].clone());
            // (the inner node may be shared, so it is written before in another's place: only if the argument stands before it)
            let Op::C(at) = b else { return None };
            (a != b && at < inner).then(|| (nodes[inner as usize].ops[1], nodes[i].ops[1]) = (b, a))
        }
        4 | 13 | 15 => {
            let i = *d.one(&of(&|n| match how {
                13 => matches!(n.tag, 8 | 9) && kids(n) > 1,
                15 => matches!(n.tag, 20 | 21 | 22 | 32 | 34 | 35 | 38 | 39 | 40 | 41 | 42) && kids(n) > 1,
                _ => kids(n) > 1,
            }))?;
            let at: Vec<usize> = (0..nodes[i].ops.len()).filter(|&k| matches!(nodes[i].ops[k], Op::C(_))).collect();
            let (a, b) = (*d.one(&at)?, *d.one(&at)?);
            (nodes[i].ops[a] != nodes[i].ops[b]).then(|| nodes[i].ops.swap(a, b))
        }
        5 => {
            let i = *d.one(&of(&|n| n.tag == 1))?;
            let (Op::N(id), Op::N(levels)) = (&nodes[i].ops[0], &nodes[i].ops[1]) else { return None };
            let near: Vec<u64> = nodes.iter().filter(|n| n.tag == 1 && n.ops[1] == Op::N(*levels)).filter_map(|n| if let Op::N(k) = n.ops[0] { Some(k) } else { None }).collect();
            let far = known.defs.get(levels).map_or(&[][..], |all| &all[all.len().saturating_sub(4000)..]);
            let from = if d.below(2) == 0 { &near[..] } else { far };
            let new = *d.one(from)?;
            (new != *id).then(|| nodes[i].ops[0] = Op::N(new))
        }
        6 => {
            let i = *d.one(&of(&|n| matches!(n.tag, 12 | 14)))?;
            let Op::N(k) = nodes[i].ops[1] else { return None };
            let new = d.below(k as usize + 3) as u64;
            (new != k).then(|| nodes[i].ops[1] = Op::N(new))
        }
        7 => {
            let i = *d.one(&of(&|n| matches!(n.tag, 8 | 9 | 10)))?;
            let at: Vec<usize> = (0..nodes[i].ops.len()).filter(|&k| matches!(nodes[i].ops[k], Op::S(_))).collect();
            let all: Vec<Op> = nodes.iter().filter(|n| matches!(n.tag, 8 | 9 | 10)).flat_map(|n| n.ops.iter().filter(|op| matches!(op, Op::S(_))).cloned()).collect();
            let (at, new) = (*d.one(&at)?, d.one(&all)?.clone());
            (new != nodes[i].ops[at]).then(|| nodes[i].ops[at] = new)
        }
        8 | 9 => {
            let i = *d.one(&of(&|n| kids(n) > 0))?;
            let at: Vec<usize> = (0..nodes[i].ops.len()).filter(|&k| matches!(nodes[i].ops[k], Op::C(_))).collect();
            let at = *d.one(&at)?;
            let Op::C(old) = nodes[i].ops[at] else { return None };
            let tag = nodes[old as usize].tag;
            let fit: Vec<u32> = (0..i as u32).filter(|&k| k != old && (how == 9 || nodes[k as usize].tag == tag)).collect();
            let new = *d.one(&fit)?;
            Some(nodes[i].ops[at] = Op::C(new))
        }
        10 => {
            let i = *d.one(&of(&|n| n.tag == 48))?;
            let Op::B(b) = &mut nodes[i].ops[1] else { return None };
            match (b.len(), d.below(3)) {
                (0, _) => b.push(1 + d.below(9) as u8),
                (_, 0) => b[0] = b[0].wrapping_add(1),
                (n, 1) => b.truncate(n - 1),
                _ => b.push(1 + d.below(100) as u8),
            }
            Some(())
        }
        11 => {
            let i = *d.one(&of(&|n| matches!(n.tag, 11 | 13 | 15)))?;
            let others: Vec<u64> = nodes.iter().filter(|n| n.tag == nodes[i].tag).filter_map(|n| if let Op::N(k) = n.ops[0] { Some(k) } else { None }).collect();
            let new = Op::N(*d.one(&others)?);
            if new != nodes[i].ops[0] { return Some(nodes[i].ops[0] = new) }
            (nodes[i].tag != 15).then(|| nodes[i].ops[1] = Op::N(d.below(3) as u64))
        }
        12 => {
            let i = *d.one(&of(&|n| matches!(n.tag, 5 | 6 | 28 | 29 | 33)))?;
            let new = [5, 6, 28, 29, 33][d.below(5)];
            let (was, n) = (nodes[i].tag, kids(&nodes[i]));
            if new == was { return None }
            match (new, n) {
                (5, 1) => { let k = nodes[i].ops[1].clone(); nodes[i].ops.push(k) }
                (6.., 2) => _ = nodes[i].ops.remove(1),
                _ => {}
            }
            nodes[i].tag = new;
            Some(())
        }
        14 => {
            let n = nodes.len();
            let at: Vec<usize> = (0..p.tail.len()).filter(|&k| matches!(p.tail[k], Op::R(_))).collect();
            let at = *d.one(&at)?;
            let new = Op::R((n - 1 - d.below(n.min(40))) as u32);
            (p.tail[at] != new).then(|| p.tail[at] = new)
        }
        16 => {
            let i = *d.one(&of(&|n| matches!(n.tag, 1 | 11 | 13 | 14 | 15) && n.ops.iter().any(|op| matches!(op, Op::L(_)))))?;
            let at: Vec<usize> = (0..nodes[i].ops.len()).filter(|&k| matches!(nodes[i].ops[k], Op::L(_))).collect();
            let at = *d.one(&at)?;
            let new = Op::L(d.below(told.levels.len()) as u32);
            (new != nodes[i].ops[at]).then(|| nodes[i].ops[at] = new)
        }
        _ => None,
    }
}

/// The part under an id that nothing else has.
fn anew(p: &Part, fresh: &mut [u64; 3]) -> Part {
    let mut p = p.clone();
    let table = usize::from(p.tag % 16) - 1;
    let Op::N(old) = p.head[0] else { unreachable!() };
    fresh[table] -= 1;
    p.head[0] = Op::N(fresh[table]);
    if table == 1 {
        for node in p.nodes.iter_mut().flatten().filter(|n| matches!(n.tag, 11..=14) && n.ops[0] == Op::N(old)) {
            node.ops[0] = Op::N(fresh[table]);
        }
    }
    p
}

struct Asker<W> {
    out: W,
    /// by what was done and what was said: how many, how many had cost more than 100 steps, more than 1000, and all steps
    rows: BTreeMap<(String, String), [u64; 4]>,
    cases: u64,
    record: u64,
}

impl<W: Write> Asker<W> {
    fn ask(&mut self, kernel: &antt_judge::Kernel, how: &str, bytes: &[u8], room: u64) -> Vec<u8> {
        let mut answer = Vec::new();
        let stands = kernel.connect().exchange(bytes, floor(room), &mut answer);
        let (_, said, steps, _) = told(&answer);
        let row = self.rows.entry((how.into(), said)).or_default();
        (row[0], row[1], row[2], row[3]) = (row[0] + 1, row[1] + u64::from(steps > 100), row[2] + u64::from(steps > 1000), row[3] + steps);
        self.cases += 1;
        let w = |out: &mut W, b: &[u8]| out.write_all(b).expect("out");
        w(&mut self.out, &self.record.to_le_bytes());
        w(&mut self.out, &[how.len() as u8]);
        w(&mut self.out, how.as_bytes());
        w(&mut self.out, &[u8::from(stands)]);
        w(&mut self.out, &(answer.len() as u32).to_le_bytes());
        w(&mut self.out, &answer);
        answer
    }
}

pub fn damage(args: &[String]) {
    let number = |name: &str, or: u64| option(args, name).map_or(or, |n| n.parse().expect("a number"));
    let (seed, every, per, first) = (number("--seed", 1), number("--every", 10), number("--per", 6), number("--first", u64::MAX));
    let most = number("--dearest", 200_000);
    let out = BufWriter::new(std::fs::File::create(option(args, "--out").expect("--out")).expect("a file"));
    let mut a = Asker { out, rows: BTreeMap::new(), cases: 0, record: 0 };
    let mut s = Session { kernels: HashMap::new(), doors: HashMap::new() };
    let mut told_by: HashMap<u32, Told> = HashMap::new();
    let mut known: HashMap<u32, Known> = HashMap::new();
    // each kernel's statements whose bodies are still to come, with their doors
    let mut waiting: HashMap<(u32, u64), (u32, Part)> = HashMap::new();
    let mut fresh = [1u64 << 31; 3];
    let mut others = 0;
    let mut x_no = 0u64;
    for rec in Records(BufReader::with_capacity(1 << 22, std::io::stdin())) {
        let x: Exchange = match rec {
            Rec::Kernel(k) => {
                s.kernels.insert(k, antt_judge::Kernel::open());
                known.insert(k, Known { defs: HashMap::new() });
                continue;
            }
            Rec::Door(d, k) => {
                s.doors.insert(d, (k, s.kernels[&k].connect()));
                continue;
            }
            Rec::X(x) => x,
        };
        x_no += 1;
        if x_no > first {
            break;
        }
        a.record = x_no;
        let mut answer = Vec::new();
        let (k, door) = s.doors.get_mut(&x.door).expect("a door");
        let k = *k;
        let stands = door.exchange(&x.frame, floor(x.room), &mut answer);
        others += u64::from(stands != x.stood || answer != x.answer);
        let f = frame::parse(told_by.entry(x.door).or_default(), &x.frame);
        let Some(f) = f else { continue };
        let kernel = &s.kernels[&k];
        let (verdict, _, steps, bytes) = told(&x.answer);
        for p in &f.parts {
            if let (1 | 17, Some(Op::N(id)), Some(Op::N(levels))) = (p.tag, p.head.first(), p.tail.first()) {
                if verdict == 0 {
                    known.get_mut(&k).expect("a kernel").defs.entry(*levels).or_default().push(*id);
                }
            }
        }
        let [p] = &f.parts[..] else { continue };
        if !matches!(p.tag, 1..=5 | 9) {
            continue;
        }
        let late = p.tag == 1 && {
            let Some(Op::N(n)) = p.tail.first() else { continue };
            matches!(p.tail.get(*n as usize + 2), Some(Op::N(4 | 5)))
        };
        if let (true, Op::N(id)) = (late, &p.head.first().unwrap_or(&Op::N(0))) {
            waiting.insert((k, *id), (x.door, p.clone()));
        }
        let statement = match (p.tag, p.head.first()) {
            (4, Some(Op::N(id))) => waiting.remove(&(k, *id)),
            _ => None,
        };
        let d = &mut Dice(seed ^ x_no.wrapping_mul(0xD6E8_FEB8_6659_FD93));
        // (dear ones are asked again less often, so that a run ends)
        let often = if steps > most { every * (steps / most) } else { every };
        if d.next() % often.max(1) != 0 || verdict == 3 {
            continue;
        }
        let told = &told_by[&x.door];
        let send = |p: Part, steps: u64, bytes: u64, told: &Told| Writer::alone(told).frame(&Frame { steps, bytes, parts: vec![p] });
        // a body goes to a holder of its own, which is stated as the first was
        let mut holder = 0;
        let mut own = |a: &mut Asker<_>, fresh: &mut [u64; 3], p: &Part, again: &mut bool| -> Option<Part> {
            match p.tag {
                1..=3 => Some(anew(p, fresh)),
                4 => {
                    let (door, statement) = statement.as_ref()?;
                    if *again || holder == 0 {
                        let new = anew(statement, fresh);
                        let Op::N(id) = new.head[0] else { unreachable!() };
                        (holder, *again) = (id, false);
                        a.ask(kernel, "a holder stated anew", &send(new, f.steps, f.bytes, &told_by[door]), x.room);
                    }
                    let mut p = p.clone();
                    p.head[0] = Op::N(holder);
                    Some(p)
                }
                _ => Some(p.clone()),
            }
        };
        let mut again = false;
        let took_it = |answer: &[u8]| answer.first() == Some(&0);
        // the limits, about what the run needed
        if d.below(3) == 0 {
            let (s, b) = (steps, bytes);
            let mut all = vec![(s, f.bytes, "steps: just enough"), (s.saturating_sub(1), f.bytes, "steps: one too few"), (s - s / 4, f.bytes, "steps: three quarters"), (s / 8, f.bytes, "steps: an eighth"), (d.below(s as usize + 1) as u64, f.bytes, "steps: any fewer")];
            all.extend([(f.steps, b, "bytes: just enough"), (f.steps, b.saturating_sub(8), "bytes: a word too few"), (f.steps, b / 2, "bytes: half"), (f.steps, d.below(b as usize + 1) as u64, "bytes: any fewer")]);
            for (steps, bytes, how) in all {
                let Some(p) = own(&mut a, &mut fresh, p, &mut again) else { break };
                again = took_it(&a.ask(kernel, how, &send(p, steps, bytes, told), x.room));
            }
        }
        for _ in 0..per {
            let mut q = p.clone();
            let how = d.below(HOW.len());
            let times = if d.below(4) == 0 { 2 } else { 1 };
            if (0..times).filter_map(|_| harm(&mut q, told, &known[&k], how, d)).count() == 0 {
                continue;
            }
            let Some(q) = own(&mut a, &mut fresh, &q, &mut again) else { break };
            again = took_it(&a.ask(kernel, HOW[how], &send(q, f.steps, f.bytes, told), x.room));
        }
        // what the reader refuses: a few, for its own sake
        if d.below(4) == 0 {
            let Some(q) = own(&mut a, &mut fresh, p, &mut again) else { continue };
            let mut b = send(q, f.steps, f.bytes, told);
            let how = d.below(4);
            match how {
                0 => b.truncate(d.below(b.len())),
                1 => b.push(d.next() as u8),
                2 => { let at = d.below(b.len()); b[at] = d.next() as u8 }
                _ => { let at = d.below(b.len()); b.insert(at, d.next() as u8) }
            }
            a.ask(kernel, ["bytes cut off", "a byte too many", "a byte changed", "a byte put in"][how], &b, x.room);
        }
    }
    a.out.flush().expect("out");
    println!("records {x_no}, other than recorded {others}; cases {}", a.cases);
    println!("{:44} {:28} {:>9} {:>9} {:>9} {:>12}", "what was done", "what it said", "cases", ">100", ">1000", "steps");
    let mut sum: BTreeMap<&str, [u64; 4]> = BTreeMap::new();
    for ((how, said), r) in &a.rows {
        println!("{how:44} {said:28} {:9} {:9} {:9} {:12}", r[0], r[1], r[2], r[3]);
        let row = sum.entry(said).or_default();
        (0..4).for_each(|k| row[k] += r[k]);
    }
    println!();
    for (said, r) in &sum {
        println!("{:44} {said:28} {:9} {:9} {:9} {:12}", "in all", r[0], r[1], r[2], r[3]);
    }
}
