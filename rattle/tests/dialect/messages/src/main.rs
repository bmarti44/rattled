// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: more ways to panic.

//! Panics in the way that its argument names.

use std::cell::{OnceCell, RefCell};
use std::collections::{HashMap, VecDeque};
use std::io::{self, BufRead, BufReader, Read, Write};
use std::os::fd::{AsRawFd, BorrowedFd, FromRawFd, OwnedFd};
use std::path::PathBuf;
use std::task::{Task, Waker};

/// It claims to write and to read more than it can.
struct Boast;

impl Write for Boast {
    fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
        Ok(bytes.len() + 1)
    }

    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

impl Read for Boast {
    fn read(&mut self, bytes: &mut [u8]) -> io::Result<usize> {
        Ok(bytes.len() + 1)
    }
}

/// It doesn't know its length, but says that it does.
struct Vague;

impl Iterator for Vague {
    type Item = u8;

    fn next(&mut self) -> Option<u8> {
        None
    }
}

impl ExactSizeIterator for Vague {}

/// A task that is more than a pointer.
struct Wide([usize; 2]);

impl Task for Wide {
    fn wake_by_ref(&self) {}

    fn waker(&self) -> Waker {
        Waker::noop().clone()
    }
}

fn main() {
    let way = std::env::args().nth(1).unwrap();
    let mut bytes = vec![1u8, 0];
    let cell = RefCell::new(0u8);
    let _reader = cell.borrow();

    let value = match way.as_str() {
        "add" => bytes[0] + 255,
        "borrow" => *cell.borrow_mut(),
        "borrowed" => unsafe { BorrowedFd::borrow_raw(-1) }.as_raw_fd() as u8,
        "consume" => {
            VecDeque::from([1u8, 0]).consume(3);
            0
        }
        "count" => (0..u128::MAX).count() as u8,
        "divide" => bytes[0] / bytes[1],
        "endless" => (255u8..).next().unwrap(),
        "extension" => PathBuf::from("a").set_extension("b/c") as u8,
        "fill" => BufReader::new(Boast).fill_buf().unwrap().len() as u8,
        "index" => bytes[2],
        "key" => HashMap::<u8, u8>::new()[&1],
        "length" => Vague.len() as u8,
        "once" => {
            let cell = OnceCell::new();
            *cell.get_or_init(|| {
                let _ = cell.set(1);
                2
            })
        }
        "owned" => unsafe { OwnedFd::from_raw_fd(-1) }.as_raw_fd() as u8,
        "radix" => u8::from_str_radix("1", bytes[0] as u32).unwrap_or(0),
        "range" => bytes[1..3][0],
        "read" => {
            Boast.read_exact(&mut bytes).unwrap();
            0
        }
        "remove" => bytes.remove(2),
        "skip" => (250u8..).nth(6).unwrap(),
        "sum" => [bytes[0], 255].iter().sum(),
        "unwrap" => way.parse().unwrap(),
        "waker" => Waker::new(Wide([0; 2])).will_wake(Waker::noop()) as u8,
        "within" => {
            bytes.copy_within(..=2, 0);
            0
        }
        "write" => {
            Boast.write_all(&bytes).unwrap();
            0
        }
        "zero" => bytes.chunks_exact(0).len() as u8,
        _ => 0,
    };
    println!("{value}");
}
