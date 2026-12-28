# TRIAL. Which small functions are refused in the form with moving places, and all that AnTT says of them.
import re, shutil, subprocess, sys
from pathlib import Path

RATTLE = Path(sys.argv[1]).resolve()
WORK = Path("/tmp/why")

FUNCTIONS = '''
fn copy_back(len: usize, distance: usize, out: &mut Vec<u8>) {
    for _ in 0..len {
        out.push(out[out.len() - distance]);
    }
}

fn no_loop(distance: usize, out: &mut Vec<u8>) {
    out.push(out[out.len() - distance]);
}

fn read_only(len: usize, distance: usize, out: &Vec<u8>) -> u8 {
    let mut last = 0;
    for _ in 0..len {
        last = out[out.len() - distance];
    }
    last
}

fn index_in_loop(len: usize, at: usize, out: &Vec<u8>) -> u8 {
    let mut last = 0;
    for _ in 0..len {
        last = out[at];
    }
    last
}

fn two_indices_in_loop(len: usize, at: usize, out: &Vec<u8>) -> u8 {
    let mut last = 0;
    for _ in 0..len {
        last = out[at] ^ out[len];
    }
    last
}

fn operator_in_loop(len: usize) -> usize {
    let mut sum = 0;
    for i in 0..len {
        sum = sum + i;
    }
    sum
}

fn two_operators_in_loop(len: usize, a: usize) -> usize {
    let mut sum = 0;
    for i in 0..len {
        sum = sum + i * a;
    }
    sum
}

fn two_operators(b: usize, a: usize) -> usize {
    b * a + a
}

fn slice_in_loop(len: usize, out: &mut [u8]) {
    for i in 0..len {
        out[i] = 1;
    }
}

fn slice_with_sum(len: usize, out: &mut [u8]) {
    for i in 0..len {
        out[len - i] = 1;
    }
}

fn array_in_loop(out: &mut [u8; 64]) {
    for i in 0..64 {
        out[i] = 1;
    }
}

fn array_with_sum(out: &mut [u32; 64]) {
    for i in 16..64 {
        out[i] = out[i - 15] ^ out[i - 2];
    }
}

fn through_a_reference(text: &[u8], at: &mut usize) {
    while *at < text.len() && text[*at] != 34 {
        *at += 1;
    }
}

fn two_loops(len: usize, out: &mut [u8]) {
    for i in 0..len {
        for j in 0..len {
            out[i * len + j] = 1;
        }
    }
}

fn nested_reads(len: usize, out: &mut [u8]) -> u8 {
    let mut last = 0;
    for i in 0..len {
        for j in 0..len {
            last = out[i * len + j];
        }
    }
    last
}

fn nested_simple(len: usize, out: &mut [u8]) {
    for i in 0..len {
        for _ in 0..len {
            out[i] = 1;
        }
    }
}

fn nested_operators(len: usize) -> usize {
    let mut sum = 0;
    for i in 0..len {
        for j in 0..len {
            sum = i * len + j;
        }
    }
    sum
}

fn two_operators_in_index(len: usize, out: &mut [u8]) {
    for i in 0..len {
        out[i * len + 1] = 1;
    }
}

fn index_of_two(len: usize, i: usize, j: usize, out: &mut [u8]) {
    out[i * len + j] = 1;
}

fn push_in_loop(len: usize, out: &mut Vec<u8>) {
    for _ in 0..len {
        out.push(1);
    }
}

fn push_first_in_loop(len: usize, out: &mut Vec<u8>) {
    for _ in 0..len {
        out.push(out[0]);
    }
}

fn push_apart(len: usize, distance: usize, out: &mut Vec<u8>) {
    for _ in 0..len {
        let it = out[out.len() - distance];
        out.push(it);
    }
}

fn write_apart(len: usize, distance: usize, out: &mut Vec<u8>) {
    for _ in 0..len {
        let at = out.len() - distance;
        out[at] = 1;
    }
}

fn main() {
    let count = std::env::args().count();
    let mut out = vec![0u8; 100];
    let mut wide = [0u32; 64];
    let mut at = 0;
    copy_back(count, 1, &mut out);
    no_loop(1, &mut out);
    println!("{} {} {}", read_only(1, 1, &out), index_in_loop(1, 1, &out), two_indices_in_loop(1, 1, &out));
    println!("{} {} {}", operator_in_loop(count), two_operators_in_loop(count, 1), two_operators(count, 1));
    slice_in_loop(count, &mut out);
    slice_with_sum(count, &mut out);
    array_in_loop(&mut [0; 64]);
    array_with_sum(&mut wide);
    through_a_reference(&out, &mut at);
    two_loops(count, &mut out);
    println!("{} {}", nested_reads(count, &mut out), nested_operators(count));
    nested_simple(count, &mut out);
    two_operators_in_index(count, &mut out);
    index_of_two(count, 1, 1, &mut out);
    push_in_loop(count, &mut out);
    push_first_in_loop(count, &mut out);
    push_apart(count, 1, &mut out);
    write_apart(count, 1, &mut out);
}
'''


def run(rattle, name):
    folder = WORK / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    # The new form is used only in crates with some names, and `places` is one.
    source = folder / "places.rt"
    source.write_text("#![dialect(Rust)]\n" + FUNCTIONS)
    done = subprocess.run([str(rattle / "rattle-run"), "--output", str(folder / "made"), str(source)],
                          capture_output=True, text=True, errors="replace", check=False)
    told = done.stdout + done.stderr
    print(f"\n== {name}: status {done.returncode}, refused:", sorted(set(re.findall(r"proof generated for `([^`]+)`", told))), flush=True)
    return told


print(run(RATTLE, "all")[:80000])
