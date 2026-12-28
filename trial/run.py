"""Throwaway: runs what build.py made, compares the outputs and gives the best of five times."""
import os, subprocess, sys, time, zlib, hashlib
from pathlib import Path
made = Path("made").resolve(); bad = 0
text = " ".join(hashlib.sha256(str(number).encode()).hexdigest() for number in range(100_000))
stream = zlib.compress(text.encode(), 6); stream = len(stream).to_bytes(4, "little") + stream
for source in sorted(made.glob("*.rt")):
    name, printed, line = source.stem, {}, []
    rust = Path(f"tools/ci/speed/{name}.rs")
    if rust.exists():
        done = subprocess.run(["rustc", "-O", "--edition=2024", "-Awarnings", "-o", made / f"{name}.rust", rust], capture_output=True, text=True)
        if done.returncode: print("rustc", name, done.stderr[-500:])
    for way in ["baseline", "fallback", "o3", "o3-unchecked", "rust"]:
        file = made / f"{name}.{way}"
        if not file.exists(): line.append(f"{way} -"); continue
        file.chmod(0o755); best = 1e9
        for _ in range(5):
            began = time.perf_counter()
            try: done = subprocess.run([file], input=stream if name == "inflate" else b"", capture_output=True, timeout=120)
            except subprocess.TimeoutExpired: done = None; break
            best = min(best, time.perf_counter() - began)
            if done.returncode: break
        if done is None or done.returncode:
            bad += 1; line.append(f"{way} FAILED {done and (done.returncode, done.stderr[-300:])}"); continue
        printed[way] = hashlib.sha256(done.stdout).hexdigest(); line.append(f"{way} {best * 1000:.1f} ms, {file.stat().st_size} B")
    same = len(set(printed.values())) == 1; bad += not same
    print(name, "SAME" if same else f"DIFFER {printed}", "|", " | ".join(line), flush=True)
sys.exit(bool(bad))
