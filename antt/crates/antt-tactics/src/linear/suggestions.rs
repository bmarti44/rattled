// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! An experiment. A proof here is a sum of the question's rows. The only numbers a caller may
//! supply are their positions, with a minus sign where an equation is to be turned around.
//! We check the sum on this call's rows and return the same kind of refutation as the solver.
//! The tactic still writes a term and the kernel still has to accept it.

use super::{Answer, Block, Constraint, Refutation, Spent};
use crate::int::Int;
use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet};
use std::sync::{Arc, Mutex, PoisonError};

const HEADER: &str = "rattled arithmetic 1\n";
const ROWS: usize = 256;
const VARIABLES: usize = 256;
const TERMS: usize = 512;
const TAKEN: usize = 32;
const ENTRIES: usize = 4096;
const ROW_BYTES: usize = 65 + TAKEN * 5;

type Key = [u8; 32];

/// Everything is private to one check. A key selects a candidate, and says nothing about its truth.
pub struct Suggestions {
    digest: fn(&[u8]) -> Key,
    offered: BTreeMap<Key, Vec<i16>>,
    results: Mutex<Results>,
}

#[derive(Default)]
struct Results {
    made: BTreeMap<Key, Vec<i16>>,
    tried: BTreeSet<Key>,
    used: usize,
    refused: usize,
}

thread_local! {
    static ACTIVE: RefCell<Option<Arc<Suggestions>>> = const { RefCell::new(None) };
}

impl Suggestions {
    /// Read the one file the caller supplied. The key is the fingerprint of a question made here.
    /// No statement, name or term is read. With no file this just records proofs.
    ///
    /// # Errors
    ///
    /// A malformed file or one larger than the limit.
    pub fn read(bytes: Option<&[u8]>, digest: fn(&[u8]) -> Key) -> Result<Arc<Self>, &'static str> {
        let mut offered = BTreeMap::new();
        if let Some(bytes) = bytes {
            let bad = "not a file of arithmetic proofs";
            if bytes.len() > HEADER.len() + ENTRIES * (ROW_BYTES + 1) || !bytes.ends_with(b"\n") {
                return Err(bad);
            }
            let text = std::str::from_utf8(bytes).map_err(|_| bad)?;
            for line in text.strip_prefix(HEADER).ok_or(bad)?.split_terminator('\n') {
                if line.len() > ROW_BYTES || offered.len() == ENTRIES {
                    return Err(bad);
                }
                let (key, proof) = read_row(line).ok_or(bad)?;
                if offered.insert(key, proof).is_some() {
                    return Err("two suggestions for one question");
                }
            }
        }
        Ok(Arc::new(Self {
            digest,
            offered,
            results: Mutex::default(),
        }))
    }

    /// Called only around the synchronous check of the host's own proof. Each call selects its own
    /// file, including those on another thread. Unwinding restores the previous one too.
    pub fn during<T>(self: &Arc<Self>, work: impl FnOnce() -> T) -> T {
        struct Before(Option<Arc<Suggestions>>);
        impl Drop for Before {
            fn drop(&mut self) {
                ACTIVE.replace(self.0.take());
            }
        }
        let _before = Before(ACTIVE.replace(Some(self.clone())));
        work()
    }

    /// The current proofs alone, in key order. Each is from this solver or checked in this run.
    pub fn written(&self) -> Vec<u8> {
        use std::fmt::Write as _;
        let results = self.results.lock().unwrap_or_else(PoisonError::into_inner);
        let mut text = HEADER.to_string();
        for (key, proof) in &results.made {
            for byte in key {
                write!(text, "{byte:02x}").expect("a string");
            }
            for row in proof {
                write!(text, " {row}").expect("a string");
            }
            text.push('\n');
        }
        text.into_bytes()
    }

    /// Uses, refusals, untried entries, and how many proofs can be saved.
    pub fn counts(&self) -> [usize; 4] {
        let r = self.results.lock().unwrap_or_else(PoisonError::into_inner);
        [
            r.used,
            r.refused,
            self.offered.len() - r.tried.len(),
            r.made.len(),
        ]
    }

    fn note(&self, key: Key, proof: Vec<i16>, used: bool) {
        let mut r = self.results.lock().unwrap_or_else(PoisonError::into_inner);
        if used {
            r.tried.insert(key);
            r.used = r.used.saturating_add(1);
        }
        r.made.insert(key, proof);
        if r.made.len() > ENTRIES {
            r.made.pop_last();
        }
    }

    fn answer(&self, rows: &[Constraint], vars: usize, most: u64) -> (Answer, Spent) {
        let Some((key, charge)) = self.question(rows, vars) else {
            return super::decide(rows, vars, most);
        };
        if charge <= most
            && let Some(proof) = self.offered.get(&key)
        {
            if let Some(clash) = checked(rows, vars, proof) {
                self.note(key, proof.clone(), true);
                let block = Block {
                    claims: Vec::new(),
                    clash,
                };
                return (
                    Answer::Refuted(Refutation {
                        given: rows.len(),
                        blocks: vec![block],
                    }),
                    Spent {
                        steps: charge,
                        long: 0,
                    },
                );
            }
            // A bad suggestion never decides the question.
            let mut r = self.results.lock().unwrap_or_else(PoisonError::into_inner);
            r.tried.insert(key);
            r.refused = r.refused.saturating_add(1);
        }
        let answer = super::decide(rows, vars, most);
        if let Answer::Refuted(it) = &answer.0
            && let Some(proof) = simple(it)
            && checked(rows, vars, &proof).is_some()
        {
            self.note(key, proof, false);
        }
        answer
    }

    fn question(&self, rows: &[Constraint], vars: usize) -> Option<(Key, u64)> {
        if vars > VARIABLES || rows.len() > ROWS || rows.is_empty() {
            return None;
        }
        let mut bytes = Vec::from((vars as u16).to_le_bytes());
        let mut terms = 0;
        for row in rows {
            if row.a.len() > TERMS - terms {
                return None;
            }
            terms += row.a.len();
            bytes.push(u8::from(row.eq));
            bytes.extend(row.c.to_i128()?.to_le_bytes());
            bytes.extend((row.a.len() as u16).to_le_bytes());
            for (x, k) in &row.a {
                if *x >= vars {
                    return None;
                }
                bytes.push(*x as u8);
                bytes.extend(k.to_i128()?.to_le_bytes());
            }
        }
        // The caller pays for checking this proof. No step count comes from the file.
        Some((
            (self.digest)(&bytes),
            (1 + vars + rows.len() + terms) as u64,
        ))
    }
}

fn read_row(line: &str) -> Option<(Key, Vec<i16>)> {
    let (text, proof) = line.split_once(' ')?;
    if text.len() != 64 || !text.bytes().all(|b| b.is_ascii_hexdigit()) {
        return None;
    }
    let mut key = [0; 32];
    for (at, part) in key.iter_mut().enumerate() {
        *part = u8::from_str_radix(&text[2 * at..2 * at + 2], 16).ok()?;
    }
    let mut all = Vec::new();
    let mut last = 0;
    for word in proof.split(' ') {
        let value = word.parse::<i16>().ok()?;
        let at = usize::from(value.unsigned_abs());
        if at <= last || at > ROWS || all.len() == TAKEN || word != value.to_string() {
            return None;
        }
        all.push(value);
        last = at;
    }
    Some((key, all))
}

fn simple(it: &Refutation) -> Option<Vec<i16>> {
    let [block] = it.blocks.as_slice() else {
        return None;
    };
    if !block.claims.is_empty() || block.clash.len() > TAKEN {
        return None;
    }
    let mut proof = Vec::new();
    for (at, k) in &block.clash {
        if *at >= ROWS || !k.abs().is_one() {
            return None;
        }
        let row = (*at + 1) as i16;
        proof.push(if k.is_neg() { -row } else { row });
    }
    proof.sort_unstable_by_key(|k| k.unsigned_abs());
    Some(proof)
}

/// Every row is nonnegative, and an equation is zero. Their sum must have a negative constant
/// and no positive coefficient, an impossibility at nonnegative values of the variables.
fn checked(rows: &[Constraint], vars: usize, proof: &[i16]) -> Option<Vec<(usize, Int)>> {
    if vars > VARIABLES || proof.len() > TAKEN {
        return None;
    }
    let mut constant = 0i128;
    let mut sum = vec![0i128; vars];
    let mut clash = Vec::new();
    let mut last = 0;
    for &position in proof {
        let number = usize::from(position.unsigned_abs());
        if number <= last || number > ROWS {
            return None;
        }
        last = number;
        let row = rows.get(number - 1)?;
        if position < 0 && !row.eq {
            return None;
        }
        let factor = i128::from(position.signum());
        constant = constant.checked_add(row.c.to_i128()?.checked_mul(factor)?)?;
        for (x, k) in &row.a {
            let value = sum.get_mut(*x)?;
            *value = value.checked_add(k.to_i128()?.checked_mul(factor)?)?;
        }
        clash.push((number - 1, Int::from(factor)));
    }
    (constant < 0 && sum.into_iter().all(|k| k <= 0)).then_some(clash)
}

pub(crate) fn decide(all: &[Constraint], vars: usize, most: u64) -> (Answer, Spent) {
    match ACTIVE.with_borrow(Clone::clone) {
        Some(it) => it.answer(all, vars, most),
        None => super::decide(all, vars, most),
    }
}
