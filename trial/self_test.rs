// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Holds and frees known amounts under the profiler, so that tool.py can say whether its dump has them.

#[path = "../rattle/bootstrap/image/allocator.rs"]
mod allocator;
#[path = "../rattle/bootstrap/image/profiled.rs"]
mod profiled;

use std::hint::black_box;

#[global_allocator]
static ALLOCATOR: profiled::Profiled = profiled::Profiled;

const MIB: usize = 1 << 20;

#[inline(never)]
fn holds_small() -> Vec<Box<[u64; 6]>> {
    let mut all = Vec::with_capacity(200 * MIB / 48);
    for i in 0..200 * MIB / 48 {
        all.push(black_box(Box::new([i as u64; 6])));
    }
    all
}

#[inline(never)]
fn holds_medium() -> Vec<Vec<u8>> {
    (0..300 * MIB / 10_000).map(|i| black_box(vec![i as u8 | 1; 10_000])).collect()
}

#[inline(never)]
fn holds_large() -> Vec<Vec<u8>> {
    (0..64).map(|_| black_box(vec![1u8; 4 * MIB])).collect()
}

/// Each grows by steps, so that blocks are moved.
#[inline(never)]
fn holds_grown() -> Vec<Vec<u32>> {
    let mut all = vec![Vec::new(); 1000];
    for i in 0..25_000u32 {
        all.iter_mut().for_each(|it| it.push(i));
    }
    all
}

/// This goes again before anyone looks.
#[inline(never)]
fn frees_all(rounds: usize) {
    for i in 0..rounds {
        let mut kept = Vec::new();
        for j in 0..20_000 {
            kept.push(black_box(vec![i as u8; 16 + j % 3000]));
        }
        kept.iter_mut().step_by(7).for_each(|it| it.extend_from_slice(&[3; 1000]));
        assert!(kept.iter().all(|it| it[0] == i as u8));
    }
}

/// 200 MiB of these are free again, but in between lie others, so that no span is.
#[inline(never)]
fn leaves_holes() -> Vec<Vec<u8>> {
    let mut all = Vec::from_iter((0..250 * MIB / 1000).map(|i| vec![i as u8; 1000]));
    let mut i = 0;
    all.retain(|_| (i, i % 5 == 0).1 | { i += 1; i % 5 == 1 });
    all
}

unsafe extern "C" {
    fn mmap(at: *mut u8, length: usize, protection: i32, flags: i32, file: i32, offset: i64) -> *mut u8;
    fn munmap(at: *mut u8, length: usize) -> i32;
}

/// Of a mapping of 64 GiB it writes 100 MiB in pieces, and only reads 50 MiB more. The pages of those are all the one page of zeros.
#[inline(never)]
fn maps_much() -> *mut u8 {
    unsafe {
        let all = mmap(std::ptr::null_mut(), 64 << 30, 3, 0x4022, -1, 0);
        assert!(all.addr() != usize::MAX);
        for i in 0..100 * 256 {
            all.add((i * 7) << 12).write_volatile(1);
        }
        for i in 0..50 * 256 {
            assert!(all.add((32 << 30) + (i << 12)).read_volatile() == 0);
        }
        all
    }
}

/// To see that a stack much deeper than what is followed does no harm.
#[inline(never)]
fn deep(depth: usize) -> Vec<Vec<u8>> {
    if depth == 0 { (0..30).map(|_| black_box(vec![5; MIB])).collect() } else { black_box(deep(depth - 1)) }
}

fn main() {
    profiled::mark("begun");
    unsafe extern "Rust" {
        safe fn rattled_heap_label(name: &str);
    }
    rattled_heap_label("the main thread");
    let small = holds_small();
    let (medium, large) = std::thread::scope(|scope| {
        let medium = scope.spawn(holds_medium);
        let large = scope.spawn(holds_large);
        for _ in 0..3 {
            scope.spawn(|| frees_all(40));
        }
        (medium.join().unwrap(), large.join().unwrap())
    });
    let (grown, holes) = (holds_grown(), leaves_holes());
    let deep = std::thread::Builder::new().stack_size(64 * MIB).spawn(|| deep(20_000)).unwrap().join().unwrap();
    let mapped = maps_much();
    profiled::mark("all is held");
    assert!(small.iter().enumerate().all(|(i, it)| it[5] == i as u64));
    drop(small);
    profiled::mark("small ones are free");
    drop((medium, large, grown, holes, deep));
    assert!(unsafe { munmap(mapped, 64 << 30) } == 0);
    profiled::mark("all is free");
    println!("the end");
}
