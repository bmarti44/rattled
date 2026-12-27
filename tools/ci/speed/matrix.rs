// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Product of two matrices of i32. Its inner loop checks each product and sum for overflow, if the build does.

fn multiply(a: &[i32], b: &[i32], c: &mut [i32], n: usize) {
    for i in 0..n {
        let to = &mut c[i * n..(i + 1) * n];
        for k in 0..n {
            let (factor, from) = (a[i * n + k], &b[k * n..(k + 1) * n]);
            for j in 0..n {
                to[j] += factor * from[j];
            }
        }
    }
}

// plain: #[unconfined]
pub fn main() {
    let n = std::env::args().count() * 768;
    let (mut a, mut b, mut c) = (vec![0i32; n * n], vec![0i32; n * n], vec![0i32; n * n]);
    for i in 0..n * n {
        a[i] = (i * 7 % 101) as i32 - 50;
        b[i] = (i * 13 % 97) as i32 - 48;
    }
    for _ in 0..4 {
        multiply(&a, &b, &mut c, n);
    }
    let mut sum = 0i64;
    for i in 0..n * n {
        sum += c[i] as i64 * (i % 5) as i64;
    }
    println!("{sum}");
}
