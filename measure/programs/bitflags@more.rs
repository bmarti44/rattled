use bitflags::bitflags;
bitflags! {
    #[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
    pub struct Flags: u32 { const A = 0b1; const B = 0b10; const C = 0b100; const ABC = Self::A.bits() | Self::B.bits() | Self::C.bits(); const HIGH = 1 << 31; }
    #[derive(Debug, Clone, Copy, PartialEq, Eq)]
    pub struct Open: i8 { const X = 1; const NEG = -128; const _ = !0; }
}
fn main() {
    for bits in (0..20u32).chain([1 << 31, u32::MAX, 0x8000_0007]) {
        let t = Flags::from_bits_truncate(bits);
        let r = Flags::from_bits_retain(bits);
        println!("{bits} {:?} {:?} {:?} {:?} {}", Flags::from_bits(bits), t, r, !t, t.bits());
        println!("  {:?}", r.iter_names().map(|(n, f)| format!("{n}={}", f.bits())).collect::<Vec<_>>());
        println!("  {:?} {} {} {}", r.iter().map(|f| f.bits()).collect::<Vec<_>>(), r.is_all(), r.is_empty(), r.contains(Flags::A | Flags::C));
        println!("  {:?} {:?} {:?} {:?}", r & Flags::ABC, r | Flags::B, r ^ Flags::ABC, r - Flags::A);
        println!("  {:b} {:x} {:o}", t, t, t);
        let mut s = String::new();
        bitflags::parser::to_writer(&r, &mut s).unwrap();
        println!("  {s} {:?}", bitflags::parser::from_str::<Flags>(&s));
    }
    let mut f = Flags::empty();
    f.insert(Flags::B); f.toggle(Flags::ABC); f.set(Flags::HIGH, true); f.remove(Flags::A);
    println!("{:?} {:?}", f, Flags::from_name("HIGH"));
    println!("{:?} {:?} {:?}", Open::all(), !Open::X, Open::from_bits_truncate(-3));
    println!("{:?}", [Flags::A, Flags::B].into_iter().collect::<Flags>());
    println!("{:?}", bitflags::parser::from_str::<Flags>("A | Q").map_err(|e| e.to_string()));
}
