fn main() {
    let (mut s, mut c, mut h) = (0, 0, 0u64);
    for x in '\0'..=char::MAX {
        let (a, b) = (unicode_ident::is_xid_start(x), unicode_ident::is_xid_continue(x));
        s += a as u32; c += b as u32;
        h = (h ^ (a as u64 | (b as u64) << 1)).wrapping_mul(0x100000001b3).rotate_left(5);
    }
    println!("{s} {c} {h:x}");
}
