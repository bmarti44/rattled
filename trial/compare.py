"""Compares `held_memory` and `quarter_of_memory` of rattle/compiler/antt-facade/src/memory.rs with what the system says.

A small program with that file holds more and more memory and prints both numbers. Each time, this script asks the system
about that process by other ways than the facade's. It ends with status 1 if a number is further off than it may be."""

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
MIB = 1 << 20
IS_MAC = sys.platform == "darwin"
faults = []

MAIN = """
#[path = "%s"]
mod memory;

fn main() {
    println!("{}", std::process::id());
    let mut blocks: Vec<Vec<u8>> = Vec::new();
    for line in std::io::stdin().lines() {
        let line = line.unwrap();
        let mib: usize = line.trim().parse().unwrap();
        // Bytes that differ, so that no page is like another.
        let mut state = mib as u64 + 1;
        let mut block = Vec::with_capacity(mib << 20);
        while block.len() < mib << 20 {
            state = state.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            block.extend_from_slice(&state.to_le_bytes());
        }
        blocks.push(block);
        let start = std::time::Instant::now();
        for _ in 0..1000 { std::hint::black_box(memory::held_memory()); }
        let nanoseconds = start.elapsed().as_nanos() / 1000;
        println!("{} {} {nanoseconds}", memory::held_memory(), memory::quarter_of_memory());
    }
}
"""


def run(*words, **more):
    return subprocess.run(words, check=True, text=True, stdout=subprocess.PIPE, **more).stdout


def by_the_system(pid, as_root):
    """What the system says that the process holds, each with the name of what said it."""
    said = {}
    if IS_MAC:
        text = run("/usr/bin/vmmap", "--summary", str(pid), stderr=subprocess.DEVNULL)
        size, unit = re.search(r"^Physical footprint:\s+([0-9.]+)([KMG])", text, re.M).groups()
        said["vmmap, physical footprint"] = float(size) * {"K": 1 << 10, "M": MIB, "G": 1 << 30}[unit]
        text = run("/usr/bin/footprint", "-f", "bytes", "-p", str(pid), stderr=subprocess.DEVNULL)
        found = re.search(r"Footprint:\s+([0-9]+) B", text) or re.search(r"phys_footprint:\s+([0-9]+)", text)
        if found:
            said["footprint"] = float(found[1])
        else:
            print(text[:1500])
        said["ps, resident only"] = float(run("ps", "-o", "rss=", "-p", str(pid))) * 1024
    else:
        text = run(*(["sudo"] if as_root else []), "cat", f"/proc/{pid}/smaps_rollup")
        parts = {name: int(size) * 1024 for name, size in re.findall(r"^(Rss|Swap):\s+(\d+) kB", text, re.M)}
        said["smaps_rollup, Rss + Swap"] = parts["Rss"] + parts["Swap"]
        said["of that swapped out"] = parts["Swap"]
        said["ps, resident only"] = float(run("ps", "-o", "rss=", "-p", str(pid))) * 1024
    return said


def case(title, command, sizes, most, needs_swap=False):
    """`most` is what the machine or the container gives."""
    print(f"\n== {title}")
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    pid = int(process.stdout.readline())
    if "docker" in command:
        # The number is the container's. Outside, the process has another one.
        pid = int(run("pgrep", "-n", "-f", "^/held-memory$"))
    for size in sizes:
        process.stdin.write(f"{size}\n")
        process.stdin.flush()
        held, quarter, nanoseconds = map(int, process.stdout.readline().split())
        said = by_the_system(pid, "sudo" in command or "docker" in command)
        exact = said.get("footprint") or said.get("smaps_rollup, Rss + Swap") or said["vmmap, physical footprint"]
        print(f"{size:5} MiB more: held_memory {held / MIB:9.3f} MiB, a call takes {nanoseconds} ns; "
              + "; ".join(f"{name} {value / MIB:.3f}" for name, value in said.items()))
        if abs(held - exact) > 1 * MIB:
            faults.append(f"{title}: held_memory gives {held}, and the system {exact:.0f}")
        if abs(quarter - most / 4) > 1024:
            faults.append(f"{title}: quarter_of_memory gives {quarter}, and a quarter of {most} is {most / 4:.0f}")
        if needs_swap and size == sizes[-1] and said["of that swapped out"] < 100 * MIB:
            faults.append(f"{title}: hardly anything was swapped out, so this case shows nothing")
    print(f"quarter_of_memory {quarter}, and a quarter of {most} is {most // 4}")
    process.stdin.close()
    process.wait()


work = ROOT / "work"
(work / "src").mkdir(parents=True)
(work / "src/main.rs").write_text(MAIN % (ROOT / "rattle/compiler/antt-facade/src/memory.rs"))
(work / "Cargo.toml").write_text(f'''[package]
name = "held-memory"
version = "0.0.0"
edition = "2024"

[dependencies]
antt-meter = {{ path = "{ROOT}/antt/crates/antt-meter" }}

[workspace]
''')
for step in (["test"], ["build"]):
    subprocess.run(["cargo", *step, "--release", "--manifest-path", str(work / "Cargo.toml")], cwd=ROOT / "antt", check=True)
program = str(work / "target/release/held-memory")
sizes = [1, 10, 100, 300, 1000]

if IS_MAC:
    memory = int(run("sysctl", "-n", "hw.memsize"))
    case("the machine", [program], sizes, memory)
else:
    text = Path("/proc/meminfo").read_text()
    memory = int(re.search(r"^MemTotal:\s+(\d+) kB", text, re.M)[1]) * 1024
    case("the machine", [program], sizes, memory)
    print(run("swapon", "--show") or "no swap")
    limited = ["sudo", "systemd-run", "--quiet", "--scope", "-p", "MemoryMax=512M", "-p", "MemorySwapMax=3G"]
    case("a control group of 512 MiB, with swap", [*limited, program], [100, 300, 1000], 512 * MIB, needs_swap=True)
    subprocess.run(["docker", "pull", "--quiet", "ubuntu:24.04"], check=True)
    contained = ["docker", "run", "--rm", "--interactive", "--memory=1g", "--volume", f"{program}:/held-memory:ro"]
    case("a container of 1 GiB", [*contained, "ubuntu:24.04", "/held-memory"], [100, 300], 1024 * MIB)

print("\n" + ("\n".join(faults) or "each number is the system's"))
sys.exit(bool(faults))
