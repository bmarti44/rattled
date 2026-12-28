fn mix(h: &mut u64, s: &str) { for b in s.bytes() { *h = (*h ^ b as u64).wrapping_mul(0x100000001b3); } *h = h.rotate_left(7); }
fn main() {
    let (mut x, mut all) = (0x9e3779b97f4a7c15u64, 0xcbf29ce484222325u64);
    let mut b = ryu::Buffer::new();
    for i in 0..200000u32 {
        x ^= x << 13; x ^= x >> 7; x ^= x << 17;
        let d = f64::from_bits(x);
        let s = b.format(d).to_string();
        if d.is_finite() { assert_eq!(s.parse::<f64>().unwrap().to_bits(), d.to_bits(), "{s}"); }
        mix(&mut all, &s);
        let f = f32::from_bits(x as u32);
        let t = b.format(f).to_string();
        mix(&mut all, &t);
        if i < 60 { println!("{s} {t}"); }
    }
    for d in [0.0, -0.0, 1.0, 0.1, 1e16, 1e15, 123456789012345680.0, 5e-324, f64::MAX, 1e-5, 1e-7, 0.3, 2.5e-3, f64::NAN, f64::INFINITY, f64::NEG_INFINITY] { println!("{}", b.format(d)); }
    println!("{all:x}");
}
