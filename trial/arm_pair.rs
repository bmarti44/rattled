// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
#[cfg(target_arch = "aarch64")]
#[target_feature(enable = "sha2,neon")]
pub fn pair(states:&mut [[u32;8];2], aa:&[[u8;64]],bb:&[[u8;64]]) {
    let [state,state_b]=states;
    use std::arch::aarch64::{
        vaddq_u32, vdupq_n_u32, vgetq_lane_u32, vsetq_lane_u32, vsha256h2q_u32, vsha256hq_u32,
        vsha256su0q_u32, vsha256su1q_u32,
    };

    macro_rules! lanes {
        ($s:expr, $i:expr) => {{
            let x = vdupq_n_u32($s[$i]);
            let x = vsetq_lane_u32::<1>($s[$i + 1], x);
            let x = vsetq_lane_u32::<2>($s[$i + 2], x);
            vsetq_lane_u32::<3>($s[$i + 3], x)
        }};
    }

    let mut abcd = lanes!(state, 0);
    let mut efgh = lanes!(state, 4);
    let mut abcd_b = lanes!(state_b, 0);
    let mut efgh_b = lanes!(state_b, 4);
    for (block,block_b) in aa.iter().zip(bb) {
        let (left, right) = (abcd, efgh);
        let words = block.as_chunks::<4>().0;
        macro_rules! first {
            ($i:expr) => {{
                let words = [
                    u32::from_be_bytes(words[$i]),
                    u32::from_be_bytes(words[$i + 1]),
                    u32::from_be_bytes(words[$i + 2]),
                    u32::from_be_bytes(words[$i + 3]),
                ];
                lanes!(words, 0)
            }};
        }
        let (mut a, mut b, mut c, mut d) = (first!(0), first!(4), first!(8), first!(12));
        let (left_b, right_b) = (abcd_b, efgh_b);
        let words = block_b.as_chunks::<4>().0;
        macro_rules! first {
            ($i:expr) => {{
                let words = [
                    u32::from_be_bytes(words[$i]),
                    u32::from_be_bytes(words[$i + 1]),
                    u32::from_be_bytes(words[$i + 2]),
                    u32::from_be_bytes(words[$i + 3]),
                ];
                lanes!(words, 0)
            }};
        }
        let (mut a_b, mut b_b, mut c_b, mut d_b) = (first!(0), first!(4), first!(8), first!(12));
        macro_rules! rounds {
            ($w:expr, $i:expr) => {{
                let wk = vaddq_u32($w, lanes!(K, $i));
                let old = abcd;
                abcd = vsha256hq_u32(old, efgh, wk);
                efgh = vsha256h2q_u32(efgh, old, wk);
            }};
        }
        macro_rules! rounds_b {
            ($w:expr, $i:expr) => {{
                let wk = vaddq_u32($w, lanes!(K, $i));
                let old = abcd_b;
                abcd_b = vsha256hq_u32(old, efgh_b, wk);
                efgh_b = vsha256h2q_u32(efgh_b, old, wk);
            }};
        }
        rounds!(a, 0);
        rounds_b!(a_b, 0);
        rounds!(b, 4);
        rounds_b!(b_b, 4);
        rounds!(c, 8);
        rounds_b!(c_b, 8);
        rounds!(d, 12);
        rounds_b!(d_b, 12);
        // Four vectors hold the last sixteen words of the message schedule.
        for i in [16, 32, 48] {
            a = vsha256su1q_u32(vsha256su0q_u32(a, b), c, d);
            a_b = vsha256su1q_u32(vsha256su0q_u32(a_b, b_b), c_b, d_b);
            rounds!(a, i);
            rounds_b!(a_b, i);
            b = vsha256su1q_u32(vsha256su0q_u32(b, c), d, a);
            b_b = vsha256su1q_u32(vsha256su0q_u32(b_b, c_b), d_b, a_b);
            rounds!(b, i + 4);
            rounds_b!(b_b, i + 4);
            c = vsha256su1q_u32(vsha256su0q_u32(c, d), a, b);
            c_b = vsha256su1q_u32(vsha256su0q_u32(c_b, d_b), a_b, b_b);
            rounds!(c, i + 8);
            rounds_b!(c_b, i + 8);
            d = vsha256su1q_u32(vsha256su0q_u32(d, a), b, c);
            d_b = vsha256su1q_u32(vsha256su0q_u32(d_b, a_b), b_b, c_b);
            rounds!(d, i + 12);
            rounds_b!(d_b, i + 12);
        }
        abcd = vaddq_u32(abcd, left);
        abcd_b = vaddq_u32(abcd_b, left_b);
        efgh = vaddq_u32(efgh, right);
        efgh_b = vaddq_u32(efgh_b, right_b);
    }
    *state = [
        vgetq_lane_u32::<0>(abcd),
        vgetq_lane_u32::<1>(abcd),
        vgetq_lane_u32::<2>(abcd),
        vgetq_lane_u32::<3>(abcd),
        vgetq_lane_u32::<0>(efgh),
        vgetq_lane_u32::<1>(efgh),
        vgetq_lane_u32::<2>(efgh),
        vgetq_lane_u32::<3>(efgh),
    ];
    *state_b = [
        vgetq_lane_u32::<0>(abcd_b),
        vgetq_lane_u32::<1>(abcd_b),
        vgetq_lane_u32::<2>(abcd_b),
        vgetq_lane_u32::<3>(abcd_b),
        vgetq_lane_u32::<0>(efgh_b),
        vgetq_lane_u32::<1>(efgh_b),
        vgetq_lane_u32::<2>(efgh_b),
        vgetq_lane_u32::<3>(efgh_b),
    ];
}
