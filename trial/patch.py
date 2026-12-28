"""TRIAL. patch.py VARIANT STAMP: changes the sources of AnTT's part for one variant. Nothing of this is meant to stay."""
import re, sys
from pathlib import Path
variant, stamp = sys.argv[1:]
def change(file, old, new):
    path = Path("antt/crates") / file if not file.startswith("rattle/") else Path(file)
    text = path.read_text()
    if text.count(old) != 1: sys.exit(f"{file} has {text.count(old)} of {old!r}")
    path.write_text(text.replace(old, new))
# The release's checked files of the logic have to serve every variant.
change("antt-elab/src/artifact.rs", 'const SOURCE_STAMP: &str = env!("ANTT_SOURCE_STAMP");', f'const SOURCE_STAMP: &str = "{stamp}";')
if variant == "fewer":
    change("antt-refiner/src/derived/mod.rs", "        let (id, levels, r) = (self.m.record_id(wire), self.own_levels(), self.m.name(\"r\"));\n        let record = self.m.record(id);",
        "        if whole.contains(\"crate-needs\") {\n            return Ok(());\n        }\n"
        "        let (id, levels, r) = (self.m.record_id(wire), self.own_levels(), self.m.name(\"r\"));\n        let record = self.m.record(id);")
    change("antt-elab/src/session/refining.rs", "            (KernelRef::Field(d), GlobalKind::Field { .. }) => has_a_body(d),",
        "            (KernelRef::Field(d), GlobalKind::Field { .. }) => has_a_body(d),\n            (KernelRef::Unadmitted, GlobalKind::Field { .. }) => true,")
    change("antt-elab/src/artifact.rs", "        if matches!(gl.kernel, KernelRef::Unadmitted) && !in_part {",
        "        if matches!(gl.kernel, KernelRef::Unadmitted) && !in_part && !matches!(gl.kind, GlobalKind::Field { .. }) {")
if variant == "counting":
    change("rattle/compiler/antt-facade/src/check.rs", "    crate::stacks::watched(move |stack| Report(work(stack)))",
        "    unsafe extern \"C\" {\n        fn __llvm_profile_write_file() -> i32;\n    }\n"
        "    let report = crate::stacks::watched(move |stack| Report(work(stack)));\n    unsafe { __llvm_profile_write_file() };\n    report")
    for old, new in (('lto = "fat"', 'lto = "thin"'), ("codegen-units = 1\n", "codegen-units = 16\n")):
        change("rattle/bootstrap/image/Cargo.toml", old, new)
