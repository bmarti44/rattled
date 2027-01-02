# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Install the observer in a private source copy. The repository's compiler never has a take path."""
import re
import shutil
import sys
from pathlib import Path

def change(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(f"unexpected {path} at {old[:60]}")
    path.write_text(text.replace(old, new))

def facade(src):
    folder = src / "check/question"
    shutil.copyfile(Path(__file__).with_name("door.rs"), folder / "door.rs")
    change(src / "check.rs", "    Run::new(project, cache, threads, stack)?.to_the_end(|_| {})",
           """    question::door::entered();
    Run::new(project, cache, threads, stack)?.to_the_end(|_| {})""")
    change(src / "check.rs", "    match held::check((project, PathBuf::from(cache), threads)) {",
           """    if std::env::var_os("RATTLED_TRIAL_STAGE").is_some() {
        return question::door::run(project, PathBuf::from(cache), threads);
    }
    match held::check((project, PathBuf::from(cache), threads)) {""")
    change(folder / "folder.rs", "impl Folder {", """impl Folder {
    pub(super) fn check_files_for_trial(&self) -> io::Result<()> {
        for path in self.files.keys() { self.bytes(path)?; }
        Ok(())
    }""")
    # Check the digest that Question::of uses, following encode_interface share for share.
    change(src / "interface.rs", "let mut halves = head.splitn", """let mut verified = Sha256::new();
        verified.bytes(&head);
        let mut block = vec![0; SHARE.min(body.len())];
        let mut hashes = Vec::new();
        for at in (body.clone()).step_by(SHARE) {
            let used = (body.end - at).min(SHARE);
            bytes.read(&mut block[..used], at).ok()?;
            hashes.extend(Sha256::digest(&block[..used]).0);
        }
        verified.bytes(&hashes);
        if verified.finish().0 != hash { return None; }
        let mut halves = head.splitn""")
    # Record the exact wire-field boundaries as well as the independent semantic field digests.
    # Neither changes a byte of the encoder or its name.
    change(folder / "sum.rs", 'write!(f, " {name}={}", start_of(*sum))', 'write!(f, " {name}={}", sum.to_hex())')
    q = src / "check/question.rs"
    change(q, "mod answer;", "mod answer;\npub(super) mod door;")
    change(q, "    bytes: Vec<u8>,", "    wire: String,\n    bytes: Vec<u8>,")
    change(q, "            bytes: to.bytes,", "            wire,\n            bytes: to.bytes,")
    fields = """format kernel_id own names texts whole lists interfaces shared passed_on records libraries
                exports held_back reported_alone indirect computed described redirects floors homes stand_in_tables
                typed_by greater_number has_few_mounts leaves_no_files""".split()
    old = q.read_text()
    writes = re.findall(r"^        .+\.write\(&mut to\);$", old, re.M)
    if len(writes) != len(fields):
        raise ValueError("the question's fields have changed")
    change(q, "        FORMAT.write", '        let mut wire = String::from("wire");\n        FORMAT.write')
    for name, statement in zip(fields, writes):
        change(q, statement, '        let start = to.bytes.len();\n' + statement +
               f'\n        wire.push_str(&format!(" {name}={{}}", Sha256::digest(&to.bytes[start..]).to_hex()));')

def rules(path):
    change(path, 'execution_requirements = reserved,', 'execution_requirements = reserved | {"no-cache": ""},')
    change(path, 'env = dict(MALLOC_TUNING, RATTLED_PROOF_TIMES = "1") if times == "on" else MALLOC_TUNING,',
           '''# For this trial only, address receipts by the first declared output.
        env = dict(MALLOC_TUNING,
                   RATTLED_TRIAL_STAGE = ctx.var["trial_stage"],
                   RATTLED_TRIAL_OUTPUT = output.short_path,
                   RATTLED_TRIAL_LIMITS = ",".join(limits_for(ctx, step)) if step != "logic" else "logic"),''')

if __name__ == "__main__":
    {"facade": facade, "rules": rules}[sys.argv[1]](Path(sys.argv[2]))
