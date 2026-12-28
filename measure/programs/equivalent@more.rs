use equivalent::{Comparable, Equivalent};
use std::cmp::Ordering;
struct Pair<A, B>(A, B);
impl<A: Equivalent<C>, B: Equivalent<D>, C, D> Equivalent<(C, D)> for Pair<A, B> { fn equivalent(&self, k: &(C, D)) -> bool { self.0.equivalent(&k.0) && self.1.equivalent(&k.1) } }
impl<A: Comparable<C>, B: Comparable<D>, C, D> Comparable<(C, D)> for Pair<A, B> { fn compare(&self, k: &(C, D)) -> Ordering { self.0.compare(&k.0).then(self.1.compare(&k.1)) } }
fn main() {
    let key = (String::from("foo"), String::from("bar"));
    let (a, b) = (String::from("foo"), String::from("baz"));
    println!("{} {}", Pair(a.clone(), String::from("bar")).equivalent(&key), Pair(a.clone(), b.clone()).equivalent(&key));
    println!("{:?} {:?}", Pair(a.clone(), b).compare(&key), Pair(String::from("a"), a).compare(&key));
}
