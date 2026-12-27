// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: rattle/examples/zlib/format/src in one file, without its contracts and ghost code,
// and with the `main` of rattle/examples/zlib/reference in Rust.

//! Decodes zlib streams, as simply as the standard says it. Each comes after its length in four bytes.

use std::io::{Read, Write};

// A parser takes from the front of its input, and gives `None` if that is wrong or ends early.

fn require(holds: bool) -> Option<()> {
    if holds { Some(()) } else { None }
}

// RFC 1951, 3.1.1: bytes as a stream of bits, and numbers in it.

/// The bits that haven't been read.
#[derive(Clone, Copy)]
struct Bits<'a> {
    bytes: &'a [u8],
    /// How many bits of the first byte have been read
    read: u8,
}

fn bits(bytes: &[u8]) -> Bits<'_> {
    Bits { bytes, read: 0 }
}

impl<'a> Bits<'a> {
    /// Each byte's lowest bit comes first.
    fn next(&mut self) -> Option<usize>
    {
        let [first, rest @ ..] = self.bytes else {
            return None
        };
        let bit = *first >> self.read & 1;
        if self.read == 7 {
            *self = bits(rest);
        } else {
            self.read += 1;
        }
        Some(bit as usize)
    }

    /// A number of `k` bits, the lowest first
    fn number(&mut self, k: usize) -> Option<usize>
    {
        let mut number = 0;
        for place in 0..k {
            number += self.next()? << place;
        }
        Some(number)
    }

    fn expect(&mut self, word: &[usize]) -> Option<()>
    {
        for &bit in word {
            require(self.next()? == bit)?;
        }
        Some(())
    }

    /// The bytes of which no bit has been read
    fn whole_bytes(self) -> &'a [u8]
    {
        if self.read == 0 {
            self.bytes
        } else {
            &self.bytes[1..]
        }
    }
}

/// The `k` low bits of `v`, the highest first
fn msb(mut k: usize, v: usize) -> Vec<usize> {
    let mut bits = Vec::new();
    while k > 0 {
        k -= 1;
        bits.push(v >> k & 1);
    }
    bits
}

// RFC 1951, 3.2.2: a prefix code, given by the lengths of its symbols' codes.
// The length 0 says that the symbol has no code.

/// How many symbols have the length `n`
fn count(lengths: &[usize], n: usize) -> usize {
    let mut count = 0;
    for &len in lengths {
        if len == n {
            count += 1;
        }
    }
    count
}

/// Step 1: how many codes have each length
fn bl_count(lengths: &[usize], len: usize) -> usize {
    if len == 0 { 0 } else { count(lengths, len) }
}

/// Step 2: the least code of each length
fn next_code(lengths: &[usize], len: usize) -> usize {
    let mut code = 0;
    for shorter in 0..len {
        code = (code + bl_count(lengths, shorter)) * 2;
    }
    code
}

/// Step 3: the symbols of one length have consecutive codes
fn code_of(lengths: &[usize], v: usize) -> usize {
    next_code(lengths, lengths[v]) + count(&lengths[..v], lengths[v])
}

/// The code as it stands in the stream
fn word(lengths: &[usize], v: usize) -> Vec<usize> {
    msb(lengths[v], code_of(lengths, v))
}

/// The lengths, with each symbol's word worked out once
// plain: #[derive(Drop)]
struct Code {
    lengths: Vec<usize>,
    words: Vec<Vec<usize>>,
}

impl Code {
    fn new(lengths: &[usize]) -> Code
    {
        let mut words = Vec::new();
        for v in 0..lengths.len() {
            words.push(word(lengths, v));
        }
        Code {
            lengths: lengths.to_vec(),
            words,
        }
    }

    /// The symbol whose word comes next
    fn symbol(&self, input: &mut Bits) -> Option<usize>
    {
        for v in 0..self.lengths.len() {
            let mut rest = *input;
            if self.lengths[v] != 0 && rest.expect(&self.words[v]).is_some() {
                *input = rest;
                return Some(v);
            }
        }
        None
    }
}

/// Kraft's sum, times 2^15: a code of `len` bits begins 2^(15 - len) of the strings of 15 bits.
fn used(lengths: &[usize]) -> usize {
    let mut used = 0;
    for &len in lengths {
        if len != 0 {
            used += (1 << 15) >> len;
        }
    }
    used
}

fn is_complete(lengths: &[usize]) -> bool {
    used(lengths) == 1 << 15
}

/// One code, of one bit
fn is_lone(lengths: &[usize]) -> bool {
    used(lengths) == 1 << 14 && count(lengths, 1) == 1
}

fn is_empty(lengths: &[usize]) -> bool {
    used(lengths) == 0
}

// RFC 1951's tables

/// 3.2.5: the least length that the symbol 257 + k stands for, and how many extra bits follow its code
static LENGTH_BASES: [usize; 29] = [
    3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131,
    163, 195, 227, 258,
];
static LENGTH_EXTRAS: [usize; 29] = [
    0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0,
];

/// The same for the distance symbol k
static DISTANCE_BASES: [usize; 30] = [
    1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537,
    2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577,
];
static DISTANCE_EXTRAS: [usize; 30] = [
    0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13,
    13,
];

/// 3.2.7: the symbols of the code length code, in the order in which their lengths arrive
static LENGTH_CODE_ORDER: [usize; 19] = [
    16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15,
];

// Adler-32, as RFC 1950 defines it in 2.2 and 9.

fn adler32(bytes: &[u8]) -> u32 {
    let (mut s1, mut s2) = (1, 0);
    for &byte in bytes {
        s1 = (s1 + byte as u32) % 65521;
        s2 = (s2 + s1) % 65521;
    }
    s2 * 65536 + s1
}

// RFC 1951: what a deflate stream decodes to.
//
// It follows zlib where that differs from the RFC.
//
// Stricter than the RFC:
//   - It refuses over 30 distance codes, where the RFC allows 32.
//
// Looser:
//   - It accepts the symbol 284 with the extra bits 31, as the length 258.
//   - It accepts a literal/length code that is one code of one bit. The RFC allows that only for distances.
//
// Where the RFC is silent:
//   - It refuses any other incomplete or oversubscribed code, but for an empty distance code.
//   - It refuses a header that gives the end of the block no code.
//   - It refuses a repeat with no previous length, and a run that passes the last length.
//   - It refuses bits that are no code's word.
//   - It ignores the bits that fill the last byte, or the byte before a stored block's length.

// ---- The stream (3.2.3)

/// It takes each byte of which it read a bit.
fn inflate(bytes: &mut &[u8]) -> Option<Vec<u8>> {
    let mut input = bits(*bytes);
    let out = blocks(&mut input)?;
    *bytes = input.whole_bytes();
    Some(out)
}

fn blocks(input: &mut Bits) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    loop {
        let bfinal = input.number(1)?;
        let btype = input.number(2)?;
        out = block(btype, out, input)?;
        if bfinal == 1 {
            return Some(out);
        }
    }
}

/// It gets the output so far, and gives it with the block's bytes added.
fn block(btype: usize, out: Vec<u8>, input: &mut Bits) -> Option<Vec<u8>> {
    match btype {
        0 => stored(out, input),
        1 => symbols(&fixed_lengths(), &fixed_distances(), out, input),
        2 => {
            let (literals, distances) = header(input)?;
            symbols(&literals, &distances, out, input)
        }
        _ => None,
    }
}

// ---- A stored block (3.2.4)

fn stored(mut out: Vec<u8>, input: &mut Bits) -> Option<Vec<u8>> {
    *input = bits(input.whole_bytes());
    let len = input.number(16)?;
    let nlen = input.number(16)?;
    require(len + nlen == 0xFFFF)?;
    for _ in 0..len {
        out.push(input.number(8)? as u8);
    }
    Some(out)
}

// ---- Compressed data (3.2.3, 3.2.5)

fn symbols(literals: &Code, distances: &Code, mut out: Vec<u8>, input: &mut Bits) -> Option<Vec<u8>> {
    loop {
        let s = literals.symbol(input)?;
        if s < 256 {
            out.push(s as u8);
        } else if s == 256 {
            return Some(out);
        } else {
            let len = match_length(s, input)?;
            let distance = match_distance(distances.symbol(input)?, input)?;
            require(distance <= out.len())?;
            copy_back(len, distance, &mut out);
        }
    }
}

/// Extra bits come lowest first, as 3.1.1 and erratum 7764 say, against the text of 3.2.5.
fn match_length(s: usize, input: &mut Bits) -> Option<usize> {
    require(s <= 285)?;
    let extra = input.number(LENGTH_EXTRAS[s - 257])?;
    Some(LENGTH_BASES[s - 257] + extra)
}

fn match_distance(s: usize, input: &mut Bits) -> Option<usize> {
    require(s <= 29)?;
    let extra = input.number(DISTANCE_EXTRAS[s])?;
    Some(DISTANCE_BASES[s] + extra)
}

/// One byte at a time, so that a match may reach into itself
fn copy_back(len: usize, distance: usize, out: &mut Vec<u8>) {
    for _ in 0..len {
        out.push(out[out.len() - distance]);
    }
}

// ---- The fixed codes (3.2.6)

fn fixed_lengths() -> Code {
    let mut lengths = Vec::new();
    lengths.extend_from_slice(&[8; 144]);
    lengths.extend_from_slice(&[9; 112]);
    lengths.extend_from_slice(&[7; 24]);
    lengths.extend_from_slice(&[8; 8]);
    Code::new(&lengths)
}

fn fixed_distances() -> Code {
    Code::new(&[5; 32])
}

// ---- Dynamic codes (3.2.7)

/// The literal/length code and the distance code
fn header(input: &mut Bits) -> Option<(Code, Code)> {
    let hlit = input.number(5)?;
    let hdist = input.number(5)?;
    let hclen = input.number(4)?;
    require(hlit + 257 <= 286 && hdist + 1 <= 30)?;

    let mut length_code = [0; 19];
    for i in 0..hclen + 4 {
        length_code[LENGTH_CODE_ORDER[i]] = input.number(3)?;
    }
    require(is_complete(&length_code))?;

    let lengths = runs(&Code::new(&length_code), hlit + 257 + hdist + 1, input)?;
    let (literals, distances) = lengths.split_at(hlit + 257);
    require((is_complete(literals) || is_lone(literals)) && literals[256] > 0)?;
    require(is_complete(distances) || is_lone(distances) || is_empty(distances))?;
    Some((Code::new(literals), Code::new(distances)))
}

/// The lengths of both codes, which a run may span
fn runs(code: &Code, total: usize, input: &mut Bits) -> Option<Vec<usize>> {
    let mut lengths = Vec::new();
    loop {
        let more = run(&lengths, code.symbol(input)?, input)?;
        lengths.extend_from_slice(&more);
        require(lengths.len() <= total)?;
        if lengths.len() == total {
            return Some(lengths);
        }
    }
}

/// The lengths that a symbol of the code length code stands for
fn run(before: &[usize], s: usize, input: &mut Bits) -> Option<Vec<usize>> {
    match s {
        0..=15 => Some(vec![s]),
        16 => Some(vec![*before.last()?; 3 + input.number(2)?]),
        17 => Some(vec![0; 3 + input.number(3)?]),
        _ => Some(vec![0; 11 + input.number(7)?]),
    }
}

// RFC 1950: what a zlib stream decodes to.
//
// It refuses a preset dictionary, and doesn't hold distances to the window that CINFO names.
// Unlike zlib, it also refuses bytes after the stream.

fn decode(stream: &[u8]) -> Option<Vec<u8>> {
    let &[cmf, flg, ..] = stream else { return None };
    require(is_header(cmf, flg))?;
    let mut rest = &stream[2..];
    let out = inflate(&mut rest)?;
    require(rest == adler32(&out).to_be_bytes().as_slice())?;
    Some(out)
}

/// CM is 8, CINFO is at most 7, FCHECK holds, and FDICT is clear.
fn is_header(cmf: u8, flg: u8) -> bool {
    cmf % 16 == 8 && cmf / 16 <= 7 && (cmf as u16 * 256 + flg as u16) % 31 == 0 && flg / 32 % 2 == 0
}

// ---- The program

fn decode_each(streams: &[u8]) -> Vec<u8> {
    let mut streams = streams;
    let mut answers: Vec<u8> = Vec::new();
    while let [a, b, c, d, more @ ..] = streams {
        let (stream, more) = more.split_at(u32::from_le_bytes([*a, *b, *c, *d]) as usize);
        match decode(stream) {
            Some(out) => {
                answers.extend_from_slice(&(out.len() as u32).to_le_bytes());
                answers.extend_from_slice(&out);
            }
            None => answers.extend_from_slice(&[0xFF; 4]),
        }
        streams = more;
    }
    answers
}

// plain: #[unconfined]
pub fn main() {
    let mut streams: Vec<u8> = Vec::new();
    std::io::stdin().read_to_end(&mut streams).unwrap();
    std::io::stdout().write_all(&decode_each(&streams)).unwrap();
}
