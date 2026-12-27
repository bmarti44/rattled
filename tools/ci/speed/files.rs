// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Writes a file of 128 MiB in pieces, reads it back five times, and counts its lines and bytes.

use std::fs::{self, File};
use std::io::{Read, Write};

// plain: #[unconfined]
pub fn main() {
    let path = "lines.txt";
    let mut piece: Vec<u8> = Vec::new();
    let mut i = std::env::args().count() as u64;
    while piece.len() < 65_536 {
        piece.push(if i % 61 == 0 { b'\n' } else { (97 + i % 26) as u8 });
        i += 1;
    }
    let mut file = File::create(path).unwrap();
    for _ in 0..2048 {
        file.write_all(&piece).unwrap();
    }
    drop(file);

    let mut buffer = vec![0u8; 16_384];
    for _ in 0..5 {
        let mut file = File::open(path).unwrap();
        let (mut lines, mut sum, mut bytes) = (0u64, 0u64, 0u64);
        loop {
            let read = file.read(&mut buffer).unwrap();
            if read == 0 {
                break;
            }
            for &byte in &buffer[..read] {
                if byte == b'\n' {
                    lines += 1;
                }
                sum += byte as u64;
            }
            bytes += read as u64;
        }
        println!("{lines} lines, {bytes} bytes, {sum}");
    }
    fs::remove_file(path).unwrap();
}
