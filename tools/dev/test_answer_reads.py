# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Review the system inputs of the facade's Cargo image when they change."""

import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Include imports and out-of-line code, even in modules not currently enabled in the image.
READ = re.compile(
    r'\b(?:std|core)::(?:fs|env|time|random|os|process|thread|io::stdin)\b|\bextern "(?:C|system)"'
    r"|\b(?:fs|env|File|OpenOptions|Instant|SystemTime|RandomState|Rng|rand|getrandom|libc|Clock|Command|Process|"
    r"tempfile|UnixStream|Random|Uuid|rand_core|rustix|nix|sysinfo|walkdir|glob|memmap2|antt_meter|antt_process_sys)::"
    r'|\bread\s*\(\s*&mut\b|\b(?:open|var)\s*\(\s*"|\b(?:set_current_dir|home_dir|temp_dir|args_os|now|'
    r"elapsed|duration_since|from_entropy|clock_getres|gettimeofday|localtime|current_exe|page_size|cpu_count|"
    r"getrusage|getpagesize|sched_getaffinity|syscall|getrandom|random_range|random_bool|rand_bytes|thread_rng)\s*\("
    r"|\b(?:libc|rand|rustix|nix|sysinfo|getrandom|rand_core|syscall|sysctl|rlimit|time_t)\b|\b(?:getenv|include_bytes|include_str|option_env|env!|read_dir|read_to_string|read_link|read_exact|read_at|"
    r"read_exact_at|read_to_end|symlink_metadata|canonicalize|metadata|available_parallelism|read_buf|read_vectored|openat|readlink|symlink|statx|utime|current_exe|current_dir|"
    r"getrlimit|address_space_limit|address_space|sysconf|rand|random|random_u64|clock_gettime|stack_address|"
    r"at_thread_entry|default_limit_with_swap|default_limit|from_entropy|stack_size|var_os|vars_os|mmap|clock|random_bytes|from_rng|timestamp|monotonic|time)\s*!?\s*\("
    r"|\.(?:is_file|is_dir|is_symlink|exists|try_exists|is_terminal|file_type|modified|elapsed|permissions|ino|dev|create_new)\("
    r"|\b(?:STACK_BYTES|RLIMIT_\w+|gettimeofday|is_x86_feature_detected|is_aarch64_feature_detected)\b|/(?:proc|sys|etc|dev)/"
)

# Names such as var and open also occur throughout the term language.
IMPORT = re.compile(r"\b(?:std|core)::[^;\n]*\b(?:env|fs|io|File|OpenOptions|Read|FileExt)\b")
SHORT = re.compile(r"\b(?:read|open|var|vars|args)\s*\(")


def sources():
    for line in (ROOT / "rattle/bootstrap/image/sources").read_text(encoding="utf-8").splitlines():
        if line.startswith(("antt/", "rattle/compiler/antt-facade/", "rattle/bootstrap/image/")):
            path = ROOT / line.split()[0]
            if path.is_dir():
                yield from sorted(path.rglob("*.rs"))
            elif path.suffix == ".rs":
                yield path


def sites():
    for path in sources():
        if str(path).endswith("project/question/fields.rs") or path.stem in ("tests", "answer_tests") or "tests" in path.parts:
            continue
        code = path.read_text(encoding="utf-8")
        code = re.sub(r"(?ms)^#\[cfg\(test\)\]\s*mod \w+ \{.*?^\}", lambda m: "\n" * m[0].count("\n"), code)
        imports = IMPORT.search(code)
        for n, line in enumerate(code.splitlines(), 1):
            text = line.strip()
            if text.startswith("//"):
                continue
            if READ.search(text) or (imports and SHORT.search(text)):
                yield str(path.relative_to(ROOT)), n, text


def inventory():
    files = {}
    for path, _, text in sites():
        files.setdefault(path, []).append(text)
    return [f"{name} {len(rows)} {hashlib.sha256(chr(10).join(rows).encode()).hexdigest()}" for name, rows in sorted(files.items())]


class Reads(unittest.TestCase):
    def test_review_each_read_in_the_image(self):
        expected = Path(__file__).with_suffix(".txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(inventory(), expected)

    def test_a_new_system_input_changes_the_list(self):
        for text in (
            "fs::read(x)",
            "x.read_link()",
            "input.read(&mut bytes)",
            'var("HOME")',
            'open("path")',
            "libc::getrlimit(x,y)",
            "Instant::now()",
            "std::env::var(x)",
            "rand::random()",
        ):
            self.assertRegex(text, READ)
