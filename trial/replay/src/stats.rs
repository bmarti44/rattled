//! How much of what the judge is asked is asked again in the same words.
use crate::frame::{self, Op, Part, Told};
use crate::{Exchange, Rec, Records};
use std::collections::hash_map::DefaultHasher;
use std::collections::{BTreeMap, HashMap};
use std::hash::{Hash, Hasher};
use std::io::BufReader;

/// The first item, by table and id, that was declared in the same words.
#[derive(Default)]
struct Same {
    like: HashMap<(u8, u64), (u8, u64)>,
    first: HashMap<u64, (u8, u64)>,
}

impl Same {
    fn of(&self, table: u8, id: u64) -> (u8, u64) {
        *self.like.get(&(table, id)).unwrap_or(&(table, id))
    }

    /// The part without names of binders, with each item under the id of the first like it, and nothing that depends on the door.
    fn words(&self, told: &Told, p: &Part, own: Option<(u8, u64)>) -> u64 {
        let h = &mut DefaultHasher::new();
        p.tag.hash(h);
        for node in p.nodes.iter().flatten() {
            node.tag.hash(h);
            let table = match node.tag {
                1 | 49 | 53 => Some(0),
                15 => Some(2),
                11 | 12 | 13 | 14 => Some(1),
                _ => None,
            };
            for (k, op) in node.ops.iter().enumerate() {
                match op {
                    Op::N(id) if k == 0 && table.is_some() => {
                        let it = (table.expect("one"), *id);
                        if own == Some(it) { (9u8, 0u64).hash(h) } else { self.of(it.0, it.1).hash(h) }
                    }
                    Op::S(s) if matches!(node.tag, 8 | 9 | 10) => told.names[*s as usize].hash(h),
                    Op::S(_) => {}
                    Op::L(l) => told.levels[*l as usize].hash(h),
                    other => other.hash(h),
                }
            }
        }
        // (level names count by their number, and ranks not at all)
        for op in &p.tail {
            match op {
                Op::W(_) => {}
                Op::B(_) if p.tag % 16 == 1 => 7u8.hash(h),
                other => other.hash(h),
            }
        }
        h.finish()
    }
}

pub fn stats(_: &[String]) {
    let records = Records(BufReader::with_capacity(1 << 22, std::io::stdin()));
    let mut told_by: HashMap<u32, Told> = HashMap::new();
    let (mut same, mut seen): (Same, HashMap<u64, u64>) = Default::default();
    let mut holder: HashMap<u64, u64> = HashMap::new();
    let mut classes: BTreeMap<String, [f64; 5]> = BTreeMap::new();
    let mut tags: BTreeMap<u8, u64> = BTreeMap::new();
    let (mut unread, mut rewritten, mut number, mut large) = (0, 0, 0u64, Vec::new());
    let mut spread: BTreeMap<u32, (u64, f64)> = BTreeMap::new();
    for rec in records {
        let Rec::X(Exchange { door, took, frame, answer, .. }) = rec else { continue };
        let told = told_by.entry(door).or_default();
        let before = [told.names.len() as u32, told.levels.len() as u32];
        let Some(f) = frame::parse(told, &frame) else {
            unread += 1;
            continue;
        };
        number += 1;
        if number % 50 == 0 && f.parts.len() == 1 {
            // the same bytes come back if it is written for this door
            let mut w = frame::Writer { told, names: (0..before[0]).map(|k| (k, k)).collect(), levels: (0..before[1]).map(|k| (k, k)).collect() };
            rewritten += 1;
            assert!(w.frame(&f) == frame, "written otherwise");
        }
        let class = frame::class(&f);
        let ms = took as f64 / 1e6;
        let (_, words, steps, _) = crate::told(&answer);
        for p in &f.parts {
            for node in p.nodes.iter().flatten() {
                *tags.entry(node.tag).or_default() += 1;
            }
        }
        let slot = spread.entry((took / 1000).checked_ilog2().unwrap_or(0)).or_default();
        (slot.0, slot.1) = (slot.0 + 1, slot.1 + ms);
        let row = classes.entry(class.into()).or_default();
        (row[0], row[1], row[4]) = (row[0] + 1.0, row[1] + ms, row[4] + steps as f64);
        if ms > 300.0 {
            large.push((ms, class, steps, frame.len(), words.clone()));
        }
        // asked before in the same words?
        let mut again = false;
        for p in &f.parts {
            let id = match p.head.first() {
                Some(Op::N(id)) => *id,
                _ => 0,
            };
            let table = match p.tag % 16 { 1 => Some(0), 2 => Some(1), 3 => Some(2), _ => None };
            let own = table.map(|t| (t, id));
            let mut key = same.words(told, p, own);
            if matches!(p.tag, 4 | 20) {
                // a body counts with the statement that it belongs to
                let h = &mut DefaultHasher::new();
                (key, holder.get(&id)).hash(h);
                key = h.finish();
            }
            if let Some(own) = own {
                match same.first.get(&key) {
                    Some(&first) => _ = same.like.insert(own, first),
                    None => _ = same.first.insert(key, own),
                }
                holder.insert(id, key);
            }
            if p.tag < 16 {
                again = *seen.entry(key).and_modify(|n| *n += 1).or_insert(1) > 1;
            }
        }
        if again {
            (row[2], row[3]) = (row[2] + 1.0, row[3] + ms);
        }
    }
    println!("not read {unread}; written again as they were {rewritten}");
    println!("{:26} {:>9} {:>11} {:>9} {:>11} {:>14}", "class", "frames", "s then", "again", "s again", "steps");
    for (class, r) in &classes {
        println!("{class:26} {:9} {:11.3} {:9} {:11.3} {:14}", r[0], r[1] / 1e3, r[2], r[3] / 1e3, r[4]);
    }
    println!("by time: 2^k us, frames, s");
    spread.iter().for_each(|(k, (n, ms))| println!("{k:3} {n:9} {:10.3}", ms / 1e3));
    large.sort_by(|a, b| b.0.total_cmp(&a.0));
    large.iter().take(20).for_each(|it| println!("{it:?}"));
    println!("tags {tags:?}");
}
