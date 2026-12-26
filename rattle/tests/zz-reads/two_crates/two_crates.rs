#![allow(unproved_code)]
use keeper::*;
fn f<'a>(x: &'a u8) -> &'static u8 { ext(None::<Kf<'a>>, x) }
fn main() {
    let kept = { let it = Box::new(7u8); let kept = f(&it); println!("{}", kept); kept };
    let others: Vec<Box<u8>> = (0..64).map(|_| Box::new(99u8)).collect();
    println!("{} {}", kept, others.len());
}
