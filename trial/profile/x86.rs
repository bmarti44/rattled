// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! How long an x86-64 instruction is, and the parts that say what it does to the stack.

/// No base register, or one that doesn't matter here.
pub const NONE: u8 = 255;
pub const RSP: u8 = 4;
pub const RBP: u8 = 5;
pub const RIP: u8 = 16;

#[derive(Clone, Copy, Debug)]
pub struct Op {
    pub len: usize,
    /// 0 for one-byte opcodes, 1 after `0f`, and so on. Those with a VEX or EVEX prefix have 8 more.
    pub map: u8,
    pub code: u8,
    pub wide: bool,
    /// The register field and the register or base of the other operand, with their fourth bits.
    pub reg: u8,
    pub rm: u8,
    /// The other operand is in memory at `rm` plus this, without an index.
    pub at: Option<i64>,
    pub imm: i64,
}

fn signed(bytes: &[u8]) -> i64 {
    let mut all = [if bytes.last().is_some_and(|it| it & 0x80 != 0) { 0xff } else { 0 }; 8];
    all[..bytes.len()].copy_from_slice(bytes);
    i64::from_le_bytes(all)
}

pub fn decode(b: &[u8]) -> Option<Op> {
    let mut i = 0;
    let mut small = false;
    while matches!(b.get(i)?, 0x66 | 0xf2 | 0xf3 | 0xf0 | 0x2e | 0x36 | 0x3e | 0x26 | 0x64 | 0x65 | 0x67) {
        small |= b[i] == 0x66;
        i += 1;
    }
    let mut rex = 0;
    if b.get(i)? & 0xf0 == 0x40 {
        rex = b[i];
        i += 1;
    }
    let mut map = 0;
    let mut code = *b.get(i)?;
    i += 1;
    match code {
        0x0f => {
            code = *b.get(i)?;
            i += 1;
            map = 1;
            if code == 0x38 || code == 0x3a {
                map = if code == 0x38 { 2 } else { 3 };
                code = *b.get(i)?;
                i += 1;
            }
        }
        0xc5 => {
            rex = (!b.get(i)? >> 7) << 2;
            (map, code) = (9, *b.get(i + 1)?);
            i += 2;
        }
        0xc4 => {
            rex = !b.get(i)? >> 5;
            (map, code) = (8 + (b[i] & 0x1f), *b.get(i + 2)?);
            i += 3;
        }
        0x62 => {
            rex = !b.get(i)? >> 5;
            (map, code) = (8 + (b[i] & 7), *b.get(i + 3)?);
            i += 4;
        }
        _ => {}
    }
    let wide = map < 8 && rex & 8 != 0;
    let has_modrm = match map {
        0 => match code {
            0x00..=0x3f => code & 7 < 4,
            0x63 | 0x69 | 0x6b | 0x80..=0x8f | 0xc0 | 0xc1 | 0xc6 | 0xc7 | 0xd0..=0xd3 | 0xd8..=0xdf | 0xf6 | 0xf7 | 0xfe | 0xff => true,
            _ => false,
        },
        1 => !matches!(code, 0x05..=0x09 | 0x0b | 0x0e | 0x30..=0x37 | 0x77 | 0x80..=0x8f | 0xa0..=0xa2 | 0xa8..=0xaa | 0xc8..=0xcf),
        9 => code != 0x77,
        _ => true,
    };
    let (mut reg, mut rm, mut at) = (0, (code & 7) | (rex & 1) << 3, None);
    if has_modrm {
        let modrm = *b.get(i)?;
        i += 1;
        reg = (modrm >> 3 & 7) | (rex & 4) << 1;
        rm = (modrm & 7) | (rex & 1) << 3;
        let mode = modrm >> 6;
        if mode != 3 {
            let mut size = [0, 1, 4][mode as usize];
            let mut plain = true;
            if modrm & 7 == 4 {
                let sib = *b.get(i)?;
                i += 1;
                rm = (sib & 7) | (rex & 1) << 3;
                plain = sib >> 3 & 7 == 4 && rex & 2 == 0;
                if mode == 0 && sib & 7 == 5 {
                    (size, plain) = (4, false);
                }
            } else if mode == 0 && modrm & 7 == 5 {
                (size, rm) = (4, RIP);
            }
            let away = signed(b.get(i..i + size)?);
            i += size;
            if !plain {
                rm = NONE;
            }
            at = Some(away);
        }
    }
    let word = if small && !wide { 2 } else { 4 };
    let size = match map {
        0 => match code {
            0x00..=0x3f => [0, 0, 0, 0, 1, word, 0, 0][code as usize & 7],
            0x68 | 0x69 | 0x81 | 0xa9 | 0xc7 => word,
            0x6a | 0x6b | 0x70..=0x80 | 0x82 | 0x83 | 0xa8 | 0xb0..=0xb7 | 0xc0 | 0xc1 | 0xc6 | 0xcd | 0xe0..=0xe7 | 0xeb => 1,
            0xa0..=0xa3 => 8,
            0xb8..=0xbf => if wide { 8 } else { word },
            0xc2 => 2,
            0xc8 => 3,
            0xe8 | 0xe9 => 4,
            0xf6 if reg & 7 < 2 => 1,
            0xf7 if reg & 7 < 2 => word,
            _ => 0,
        },
        1 | 9 => match code {
            0x80..=0x8f if map == 1 => 4,
            0x70..=0x73 | 0xa4 | 0xac | 0xba | 0xc2 | 0xc4..=0xc6 => 1,
            _ => 0,
        },
        3 | 11 => 1,
        _ => 0,
    };
    let imm = signed(b.get(i..i + size)?);
    Some(Op { len: i + size, map, code, wide, reg, rm, at, imm })
}
