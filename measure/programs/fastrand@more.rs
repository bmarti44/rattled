fn main() {
    let mut r = fastrand::Rng::with_seed(42);
    for i in 1..40u32 {
        println!("{} {} {} {} {}", r.u64(..), r.u32(1..=i), r.i32(-5..i as i32), r.u8(b'a'..=b'z'), r.i128(..));
        println!("{:?} {:?} {} {} {:?}", r.f64(), r.f32(), r.bool(), r.alphanumeric(), r.char('a'..='\u{ffff}'));
        println!("{} {} {}", r.usize(..i as usize), r.digit(16), r.lowercase());
    }
    let mut v: Vec<u32> = (0..50).collect();
    r.shuffle(&mut v);
    println!("{v:?} {:?} {:?}", r.choice(v.iter()), r.choose_multiple(v.iter(), 7));
    let mut b = [0u8; 37]; r.fill(&mut b);
    println!("{b:?} {:?} {}", r.fork().u64(..), r.get_seed());
}
