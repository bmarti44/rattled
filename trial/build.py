"""Throwaway: builds each program of tools/ci/speed for ARM64 with each generator."""
import re, subprocess, sys
from pathlib import Path
sources = sorted(Path("tools/ci/speed").glob("*.rs")) + [Path("rattle/targets/aarch64-linux/tests/hello/src/main.rt")]
library = ["core", "os", "access", "heap", "global", "alloc", "std"]
out = Path("made").resolve(); out.mkdir(exist_ok=True)
bad = 0
for source in sources:
    name = "hello" if source.stem == "main" else source.stem
    text = re.sub(r"^( *).*// plain: (.*)$", r"\1\2", source.read_text(), flags=re.MULTILINE)
    (out / f"{name}.rt").write_text(text)
    for way, options in {"o3": ["-O3", "--no-fallback"], "o3-unchecked": ["-O3", "--no-fallback", "--unchecked"], "fallback": ["-O3"], "baseline": ["--baseline"]}.items():
        words = ["rattle/build/rattle", "build", "--unproved", *options, "--library-crates", ",".join(library), "--crate-name", name,
                 "--output", str(out / f"{name}.{way}"), *[f"{it}=rattle/bazel-bin/library/{it}/{it}.rti" for it in library],
                 f"{name}={out}/{name}.rt,core,std"]
        done = subprocess.run(words, capture_output=True, text=True, timeout=900)
        said = (done.stdout + done.stderr)[-1500:]
        print(f"== {name} {way}: status {done.returncode}\n{said}", flush=True)
        bad += done.returncode != 0 and not (name == "threads" and way.startswith("o3"))
sys.exit(bool(bad))
