// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
// Standalone, built once per revision in a temporary directory.
#![allow(dead_code)]
mod sha_ni;
mod hash;
mod checksum;
use sha_ni::compress as sha256_by_the_cpu;
use std::{hint::black_box, time::Instant};
fn measure<T>(what:&str, n:usize, mut go:impl FnMut()->T) {
    let runs=(32*1024*1024/(n.max(256))).max(4);
    black_box(go());
    let t=Instant::now();
    for _ in 0..runs { black_box(go()); }
    println!("{what} {n} {runs} {}", t.elapsed().as_nanos());
}
fn main(){
    let input:Vec<u8>=(0..(2<<20)+16).map(|i|((i*97+13)%251) as u8).collect();
    for n in [19,55,56,64,256,4096,65536,1048576] {
        let s=&input[3..][..n];
        let expected=hash::Sha256::digest(s);
        let mut buf=vec![0u8;n];
        let hash=|s:&[u8],k:usize| {
            let mut h=hash::Sha256::new();
            for chunk in s.chunks(k) { h.update(chunk); }
            h.finish()
        };
        measure("whole",n,||hash::Sha256::digest(black_box(s)));
        measure("copied",n,||{
            buf.copy_from_slice(black_box(s));
            hash::Sha256::digest(black_box(&buf))
        });
        for k in [8,64,1024,65536,65536,1024,64,8] {
            if k>=n {continue}
            assert_eq!(expected,hash(s,k));
            measure(&format!("chunk-{k}"),n,||hash(black_box(s),k))
        }
        measure("copied",n,||{
            buf.copy_from_slice(black_box(s));
            hash::Sha256::digest(black_box(&buf))
        });
        measure("whole",n,||hash::Sha256::digest(black_box(s)));
        measure("xxh",n,||{
            let mut h=checksum::Xxh64::new();
            h.update(black_box(s));
            h.finish()
        });
        println!("answer {n} {}",expected.to_hex());
    }
    if !sha_ni::compress(&mut [0;8],&[]) {println!("portable"); return;}
    for n in [64,512,4096,65536,1048576] {
        let a=input[3..3+n].as_chunks::<64>().0;
        let b=input[7..7+n].as_chunks::<64>().0;
        let serial=|| {
            let mut states=[[1;8],[2;8]];
            assert!(sha_ni::compress(&mut states[0],black_box(a)));
            assert!(sha_ni::compress(&mut states[1],black_box(b)));
            states
        };
        let together=|| {
            let mut states=[[1;8],[2;8]];
            // SAFETY: compress above tested all the features of this CPU for the same routine.
            unsafe { sha_ni::pair(&mut states,black_box(a),black_box(b)) }
            states
        };
        assert_eq!(serial(),together());
        measure("serial",2*n,serial);
        measure("together",2*n,together);
        measure("together",2*n,together);
        measure("serial",2*n,serial);
    }
}
