// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Ordinary functions with raw pointers or `unsafe` code that can't replace a box or a reference.

#![allow(unproved_code)]

use std::collections::HashMap;
use std::fmt::Write;
use std::future::Future;
use std::pin::pin;
use std::task::{Context, Poll, Waker};

#[derive(Clone, Debug, Default)]
struct Node { left: Option<Box<Node>>, right: Option<Box<Node>>, key: u32, count: u32, name: String }

#[derive(Debug)]
struct Tree { root: Box<Node>, size: usize, log: Vec<String>, fixed: Box<[u32; 4]>, rows: Vec<Box<[u32]>>, table: Box<[u32]> }

#[derive(Debug)]
struct Writer<'a> { out: &'a mut Vec<u8>, text: &'a mut String, n: usize, boxed: Box<Vec<u8>> }

impl Node {
    fn transmuted_number(&mut self, bytes: [u8; 4]) { let k = &mut self.key; note(); let c = &mut self.count; *k += unsafe { std::mem::transmute::<[u8; 4], u32>(bytes) }; *c += *k; self.name.push_str(&self.count.to_string()); }
}

fn note() {}
fn hash(k: u32) -> usize { k as usize % 4 }
fn len_of(b: &[u8]) -> usize { unsafe { *(&b.len() as *const usize) } }

impl Writer<'_> {
    fn next(&self) -> u8 { self.n as u8 }
    fn push_of_self(&mut self) { let _ = unsafe { *self.out.as_ptr() }; self.out.push(self.next()); }
    fn push_of_field(&mut self) { let _ = unsafe { *self.out.as_ptr() }; self.out.push(self.n as u8); }
    fn push_of_len(&mut self) { let _ = unsafe { *self.out.as_ptr() }; self.out.push(self.out.len() as u8); }
    fn push_of_call(&mut self) { let _ = unsafe { *self.out.as_ptr() }; self.out.push(hash(self.n as u32) as u8); }
    fn boxed_len(&mut self) { let _ = unsafe { *self.out.as_ptr() }; self.boxed.push(self.boxed.len() as u8); }
    fn format(&mut self) { let _ = unsafe { *self.out.as_ptr() }; self.text.push_str(&format!("{}", self.n)); }
    fn extend(&mut self) { let _ = unsafe { *self.out.as_ptr() }; self.out.extend_from_slice(self.text.as_bytes()); }
    fn resize(&mut self) { let n = self.out.len(); unsafe { self.out.set_len(n) }; self.out.resize(self.out.len() + self.next() as usize, 0); }
    fn write(&mut self) { let _ = unsafe { *self.out.as_ptr() }; write!(self.text, "{}", self.next()).unwrap(); }
    fn push_by_pointer(&mut self) { let p = self.out.as_mut_ptr(); unsafe { *p += 1 }; self.out.push(self.next()); }
    fn truncate(&mut self) { let _ = unsafe { *self.out.as_ptr() }; self.out.truncate(self.out.iter().position(|b| *b == 0).unwrap_or(self.out.len())); }
}

impl Tree {
    fn two_fields(&mut self) { let _ = unsafe { *self.table.as_ptr() }; let k = &mut self.root.key; note(); let c = &mut self.root.count; *k += *c; }
    fn two_children(&mut self) { let _ = unsafe { *self.table.as_ptr() }; let l = &mut self.root.left; note(); let r = &mut self.root.right; std::mem::swap(l, r); }
    fn arguments(&mut self) { let _ = unsafe { *self.table.as_ptr() }; both(&mut self.root.key, hash(1), &mut self.root.count); }
    fn index_by_call(&mut self, k: u32) { let _ = unsafe { *self.table.as_ptr() }; self.fixed[hash(k)] += 1; }
    fn index_of_slice(&mut self, k: u32) -> u32 { let _ = unsafe { *self.table.as_ptr() }; self.table[hash(k)] = 1; self.table[hash(k)] }
    fn row_by_call(&mut self, k: u32) -> u32 { let _ = unsafe { *self.table.as_ptr() }; self.rows[0][hash(k)] }
    fn row_by_calls(&mut self, k: u32) { let _ = unsafe { *self.table.as_ptr() }; self.rows[hash(k)][hash(k)] = 1; }
    fn nested_box(&mut self) { let _ = unsafe { *self.table.as_ptr() }; if let Some(l) = &mut self.root.left { let k = &mut l.key; note(); l.count += 1; let _ = k; } }
    fn insert(&mut self, key: u32) { let _ = unsafe { *self.table.as_ptr() }; let mut at = &mut self.root; while key < at.key && at.left.is_some() { at.count += 1; at = at.left.as_mut().unwrap(); } at.count = key; }
    fn two_fields_by_pointer(&mut self, bytes: &mut [u8]) { let p = bytes.as_mut_ptr(); let k = &mut self.root.key; unsafe { p.write(4) }; note(); let c = &mut self.root.count; *k += *c; }
    fn match_box(&mut self) { let _ = unsafe { *self.table.as_ptr() }; let Node { left, right, .. } = &mut *self.root; note(); std::mem::swap(left, right); }
    fn push_log(&mut self) { let _ = unsafe { *self.table.as_ptr() }; self.log.push(self.root.name.clone()); }
    fn index_method(&mut self, k: u32) -> u32 { let _ = unsafe { *self.table.as_ptr() }; self.table[self.slot(k)] }
    fn slot(&self, k: u32) -> usize { k as usize % self.table.len() }
    fn closure_on_box(&mut self) { let mut act = || { let mut add = || self.root.count += 1; add(); self.root.key }; self.size = act() as usize; }
    fn closure_beside_numbers(&mut self) { let p = self.table.as_ptr(); let mut act = || self.root.count += 1; let _ = unsafe { *p }; act(); }
    fn closure_on_whole_box(&mut self) -> Box<Node> { let _p = &raw mut *self.root; let copy = || self.root.clone(); copy() }
    fn closure_with_borrowed_box(&mut self) -> u32 { let _p = &raw mut *self.root; let read = || { let root = &self.root; root.key }; read() }
    fn closure_that_swaps(&mut self, other: &mut Box<Node>) { let _p = &raw mut *self.root; let mut act = || std::mem::swap(&mut self.root, other); act() }
    fn closure_that_assigns(&mut self, key: u32) { let _p = &raw mut *self.root; let mut act = || self.root = node(key); act() }
    fn name_of_root(&mut self) { let _ = unsafe { *self.table.as_ptr() }; self.root.name.push_str(&self.root.key.to_string()); }
}
fn both(a: &mut u32, n: usize, b: &mut u32) { *a += n as u32; *b += 1; }

fn first_of_array(a: [String; 2]) -> String { unsafe { std::hint::assert_unchecked(true) }; let [first, _] = a; first }
fn closure_on_shared(all: &[Box<Node>]) -> u32 { let first: *const Node = &*all[0]; let mut n = 0; for one in all { let read = || one.key; if !std::ptr::eq(first, &**one) { n += read(); } } n }
fn map(m: &mut HashMap<u32, Box<Node>>) { unsafe { std::hint::assert_unchecked(true) }; let n = m.get_mut(&1).unwrap(); let k = &mut n.key; note(); let c = &mut n.count; *k += *c; }
fn loop_with_name(all: &mut Vec<Box<Node>>) { unsafe { std::hint::assert_unchecked(true) }; for n in all.iter_mut() { let k = &mut n.key; note(); n.count += 1; let c = &mut n.name; c.clear(); } let _ = all; }
fn loop_both(all: &mut Vec<Box<Node>>) { unsafe { std::hint::assert_unchecked(true) }; for n in all.iter_mut() { let k = &mut n.key; note(); let c = &mut n.count; *k += *c; } }
fn vecs(all: &mut Vec<Vec<u32>>, i: usize) { unsafe { std::hint::assert_unchecked(true) }; let n = all.len(); all[i % n].push(hash(1) as u32); let l = all[0].len(); all[hash(1)][hash(2)] = l as u32; }
fn sum(total: &mut u32, of: &[u32]) { unsafe { std::hint::assert_unchecked(true) }; *total += of.iter().sum::<u32>(); }
fn refs(a: &mut &mut Vec<u8>) { unsafe { std::hint::assert_unchecked(true) }; a.push(hash(1) as u8); a.push(a.len() as u8); }

async fn ready() -> u8 { 1 }
async fn await_argument(out: &mut Vec<u8>) { unsafe { std::hint::assert_unchecked(true) }; out.push(ready().await); }
async fn await_box(w: &mut Writer<'_>) { unsafe { std::hint::assert_unchecked(true) }; w.out.push(ready().await); w.boxed.push(ready().await); }
fn loop_by_pointer(all: &mut [Box<Node>], bytes: &mut [u8]) { let p = bytes.as_mut_ptr(); for (i, n) in all.iter_mut().enumerate() { let k = &mut n.key; unsafe { *p.add(i) = hash(i as u32) as u8 }; let c = &mut n.count; *k += *c; } }

fn block_on<F: Future>(future: F) -> F::Output {
    let mut future = pin!(future);
    loop {
        if let Poll::Ready(output) = future.as_mut().poll(&mut Context::from_waker(Waker::noop())) {
            return output;
        }
    }
}

fn node(key: u32) -> Box<Node> {
    Box::new(Node { key, count: 1, name: format!("n{key}"), ..Node::default() })
}

fn main() {
    let (mut out, mut text) = (vec![1, 2], String::from("text"));
    let mut writer = Writer { out: &mut out, text: &mut text, n: 3, boxed: Box::new(vec![9]) };
    writer.push_of_self();
    writer.push_of_field();
    writer.push_of_len();
    writer.push_of_call();
    writer.boxed_len();
    writer.format();
    writer.extend();
    writer.resize();
    writer.write();
    writer.push_by_pointer();
    block_on(await_box(&mut writer));
    println!("{writer:?}");
    writer.truncate();
    println!("{writer:?}");

    let mut tree = Tree {
        root: node(8),
        size: 1,
        log: Vec::new(),
        fixed: Box::new([0; 4]),
        rows: (0..4).map(|row| vec![row; 4].into_boxed_slice()).collect(),
        table: vec![5; 4].into_boxed_slice(),
    };
    tree.root.left = Some(node(4));
    let mut bytes = [0; 4];
    tree.two_fields();
    tree.arguments();
    tree.index_by_call(6);
    println!("{} {}", tree.index_of_slice(7), tree.row_by_call(1));
    tree.row_by_calls(2);
    tree.nested_box();
    tree.insert(3);
    tree.two_children();
    tree.push_log();
    tree.name_of_root();
    tree.two_fields_by_pointer(&mut bytes);
    println!("{} {tree:?} {bytes:?}", tree.index_method(3));
    tree.match_box();
    println!("{:?} {:?}", tree.root, tree.size);
    tree.closure_on_box();
    tree.closure_beside_numbers();
    println!("{} {}", tree.root.count, tree.size);
    let mut other = tree.closure_on_whole_box();
    other.key = tree.closure_with_borrowed_box() + 1;
    tree.closure_that_swaps(&mut other);
    println!("{} {}", tree.root.key, other.key);
    tree.closure_that_assigns(6);
    println!("{} {}", tree.root.key, closure_on_shared(&[node(1), node(2), node(3)]));

    println!("{} {}", first_of_array([String::from("first"), String::from("second")]), len_of(b"four"));
    let mut number = node(1);
    number.transmuted_number([1; 4]);
    println!("{number:?}");
    let mut by_key = HashMap::from([(1, node(1))]);
    map(&mut by_key);
    let mut all = vec![node(1), node(2)];
    loop_both(&mut all);
    loop_by_pointer(&mut all, &mut bytes);
    println!("{by_key:?} {all:?} {bytes:?}");
    loop_with_name(&mut all);
    let mut lists = vec![vec![0; 4]; 4];
    vecs(&mut lists, 5);
    let mut total = 1;
    sum(&mut total, &[2, 3]);
    let mut list = vec![7];
    refs(&mut &mut list);
    block_on(await_argument(&mut list));
    println!("{all:?} {lists:?} {total} {list:?}");
}
