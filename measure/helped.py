"""What Cargo would tell the compiler about each library, and what a person would have to help with."""
import json, os, pathlib, re, shutil, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rust_items import File
R = None
LIBRARY = "core,os,access,heap,global,alloc,std"
WINDOWS = {"windows-sys", "windows_x86_64_msvc", "windows_x86_64_gnu", "windows-targets", "windows_aarch64_msvc", "windows_i686_msvc", "windows_i686_gnu", "windows_aarch64_gnullvm", "windows_x86_64_gnullvm", "windows-link"}
BIG_C = {"aws-lc-sys"}

# What the build scripts of these versions print for rustc 1.100 on x86-64 Linux, from reading them. Nothing runs them.
CFGS = {"rustix": ["linux_raw_dep", "linux_raw", "linux_like", "linux_kernel", "lower_upper_exp_for_non_zero", "rustc_diagnostics"],
        "proc-macro2": ["wrap_proc_macro", "proc_macro_span_location", "proc_macro_span_file"],
        "serde": ["if_docsrs_then_no_serde_core"], "serde_json": ['fast_arithmetic="64"']}
FEATURE_CFG = """#[macro_export]
#[doc(hidden)]
macro_rules! __feature_cfg {
    ($all:tt [$feature:tt, $($rest:tt)*] => $body:expr) => { $crate::__feature_cfg!($all [$($rest)*] => $body) };
    ($all:tt [] => $body:expr) => { $crate::__unless_target_features!(@check $all => $body) };
}
"""


RENAMED = {"digest": [("common", "crypto_common")], "rustls": [("pki_types", "rustls_pki_types")], "rustls-webpki": [("pki_types", "rustls_pki_types")]}


def private(version, more=""):
    return "#[doc(hidden)]\npub mod __private%s {\n    #[doc(hidden)]\n    pub use crate::private::*;\n}\n%s" % (version, more)


WRITTEN = {("cpufeatures", "feature_cfg.rs"): FEATURE_CFG, ("thiserror", "private.rs"): private("21"), ("serde_core", "private.rs"): private("230"),
           ("serde", "private.rs"): private("230", "use serde_core::__private230 as serde_core_private;\n"), ("serde_json", "private.rs"): private("157")}


def resolver(crates):
    global R
    if R is None:
        os.chdir(crates.parent)
        for f in ("crates.json", "extra.json"): shutil.copy(HERE / f, crates.parent / f)
        import resolve
        R = resolve
    return R


def folder(n): return f"{n}-{R.CR[n]['version']}"
def library(n):
    l = R.TOML[n].get("lib", {})
    return l.get("name", n).replace("-", "_"), l.get("path", "src/lib.rs"), l.get("proc-macro", False)
def edition(n): return R.TOML[n]["package"].get("edition", "2015")
def top(): return [c["name"] for c in json.load(open(HERE / "crates.json"))]


def env(n):
    v = R.TOML[n]["package"]["version"]
    parts = re.match(r"(\d+)\.(\d+)\.(\d+)(?:-([^+]*))?", v).groups()
    return dict(CARGO_PKG_VERSION=v, CARGO_PKG_NAME=n, CARGO_PKG_VERSION_MAJOR=parts[0], CARGO_PKG_VERSION_MINOR=parts[1], CARGO_PKG_VERSION_PATCH=parts[2], CARGO_PKG_VERSION_PRE=parts[3] or "",
                CARGO_CRATE_NAME=library(n)[0], OUT_DIR="/out", CARGO_PKG_AUTHORS="", CARGO_PKG_DESCRIPTION="", CARGO_PKG_REPOSITORY="", CARGO_PKG_HOMEPAGE="", CARGO_PKG_RUST_VERSION=R.TOML[n]["package"].get("rust-version", ""))


def with_conditions(text, names):
    """Writes all(), which holds, for each condition that a build script would set."""
    F, out, last, i = File(text), [], 0, 0
    names = {re.sub(r"\s", "", x) for x in names}
    while i < len(F.toks):
        o = i + 1 + (F.t(i + 1) == "!")
        if F.t(i) in ("cfg", "cfg_attr") and F.t(o) == "(" and o in F.match:
            for j in range(o + 1, F.match[o]):
                whole = F.t(j) + F.t(j + 1) + F.t(j + 2) if F.t(j + 1) == "=" else F.t(j)
                if whole in names:
                    end = j + 2 if F.t(j + 1) == "=" else j
                    out += [text[last:F.toks[j][1]], "all()"]; last = F.toks[end][2]
            i = F.match[o]
        i += 1
    return "".join(out) + text[last:]


ALLOW = "#![allow(unproved_code)] "


def prepare(n, crates, to, allow):
    """A copy with the conditions that a build script would set, and with the permission for unproved code if asked."""
    shutil.rmtree(to, ignore_errors=True)
    shutil.copytree(crates / folder(n), to)
    root = to / library(n)[1]
    s = root.read_text("utf8")
    if allow: root.write_text(("\ufeff" + ALLOW + s[1:]) if s.startswith("\ufeff") else ALLOW + s, "utf8")
    for f in to.rglob("*.rs"):
        try: s = f.read_text("utf8")
        except UnicodeDecodeError: continue
        t = s
        if n in CFGS and f.name != "build.rs": t = with_conditions(t, CFGS[n])
        for k, p in RENAMED.get(n, []): t = re.sub(r"(?<![\w:.])((?:::)?)" + k + r"(?=::|;| as )", r"\1" + p, t)
        if t != s: f.write_text(t, "utf8")
