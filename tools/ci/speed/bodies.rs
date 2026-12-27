// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Five bodies that pull on each other, four million steps, in f64.

#[derive(Clone, Copy)]
struct Body {
    at: [f64; 3],
    speed: [f64; 3],
    mass: f64,
}

fn step(bodies: &mut [Body; 5], time: f64) {
    for i in 0..5 {
        for j in i + 1..5 {
            let (one, other) = (bodies[i], bodies[j]);
            let mut apart = [0.0f64; 3];
            let mut square = 0.0;
            for k in 0..3 {
                apart[k] = one.at[k] - other.at[k];
                square += apart[k] * apart[k];
            }
            let pull = time / (square * square.sqrt());
            for k in 0..3 {
                bodies[i].speed[k] -= apart[k] * other.mass * pull;
                bodies[j].speed[k] += apart[k] * one.mass * pull;
            }
        }
    }
    for i in 0..5 {
        for k in 0..3 {
            bodies[i].at[k] += time * bodies[i].speed[k];
        }
    }
}

fn energy(bodies: &[Body; 5]) -> f64 {
    let mut sum = 0.0;
    for i in 0..5 {
        let body = bodies[i];
        for k in 0..3 {
            sum += 0.5 * body.mass * body.speed[k] * body.speed[k];
        }
        for j in i + 1..5 {
            let mut square = 0.0;
            for k in 0..3 {
                let apart = body.at[k] - bodies[j].at[k];
                square += apart * apart;
            }
            sum -= body.mass * bodies[j].mass / square.sqrt();
        }
    }
    sum
}

// plain: #[unconfined]
pub fn main() {
    let still = Body { at: [0.0; 3], speed: [0.0; 3], mass: 40.0 };
    let mut bodies = [still; 5];
    for i in 1..5 {
        let far = 3.0 + 4.0 * i as f64;
        bodies[i] = Body { at: [far, 0.5 * i as f64, 0.25], speed: [0.0, (40.0 / far).sqrt(), 0.125], mass: 0.01 * i as f64 };
    }
    for _ in 0..std::env::args().count() * 4_000_000 {
        step(&mut bodies, 0.001);
    }
    // Its bits, so that no build may round in another way.
    println!("{:016x}", energy(&bodies).to_bits());
}
