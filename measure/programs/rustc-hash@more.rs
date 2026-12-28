use rustc_hash::{FxHashMap, FxHashSet, FxHasher};
use std::hash::{Hash, Hasher};
fn h<T: Hash>(t: T) -> u64 { let mut h = FxHasher::default(); t.hash(&mut h); h.finish() }
fn main() {
    let text = "The quick brown fox jumps over the lazy dog, twice and then once more.";
    for i in 0..=text.len() { let mut x = FxHasher::default(); x.write(text[..i].as_bytes()); println!("{i} {:x}", x.finish()); }
    println!("{:x} {:x} {:x} {:x} {:x}", h(1u8), h(77u16), h(5u32), h(9u64), h(u128::MAX - 3));
    println!("{:x} {:x} {:x}", h((1u8, 2u64)), h("a"), h([1u16, 2, 3]));
    let mut m: FxHashMap<String, usize> = FxHashMap::default();
    for w in text.split(' ') { *m.entry(w.to_string()).or_default() += w.len(); }
    let mut v: Vec<_> = m.into_iter().collect(); v.sort(); println!("{v:?}");
    let s: FxHashSet<u32> = (0..1000).map(|x| x * x % 97).collect(); println!("{}", s.len());
}
