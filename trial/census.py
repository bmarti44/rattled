# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Trial only. Count the original workspace tests, including their subprocesses."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

# An attempt has one line even if a stale artifact causes a second attempt.
# CPU here is only that of the prelude thread. No timing from here enters ABBA.
HELPERS = r"""
thread_local! {
    static OBSERVED: std::cell::RefCell<Vec<(String, u64)>> = const { std::cell::RefCell::new(Vec::new()) };
}

fn gate_cpu() -> u64 {
    std::fs::read_to_string("/proc/thread-self/schedstat").ok()
        .and_then(|s| s.split_whitespace().next()?.parse().ok()).unwrap_or(u64::MAX)
}

fn gate_phase(name: &str) {
    let now = gate_cpu();
    OBSERVED.with_borrow_mut(|v| v.push((name.to_owned(), now)));
}
"""
OPEN = r"""
        OBSERVED.with_borrow_mut(Vec::clear);
        gate_phase("open");
        let result = prelude(scope, &opts, file, how);
        gate_phase("end");
        // Keep counts apart from performance comparisons. Don't log paths or source.
        let ns = opts.natives;
        let l = opts.limits;
        let diagnostic = if ns.registry().names().len() > ns.names().len() {
            file.map(|p| crate::artifact::sha256(p.as_os_str().as_encoded_bytes()))
        } else { None };
        let line = serde_json::json!({
            "pid": std::process::id(), "entry": match entry { None=>"modules", Some("")=>"host", _=>"file" },
            "build": crate::artifact::kernel_build(),
            "kernel": opts.kernel.map(|k| k.name), "registry": ns.registry().names(), "enabled": ns.names(),
            "added": added, "path": diagnostic, "limits": [l.max_steps, l.max_bytes, l.stack.bytes() as u64],
            "arena": format!("{:?}", l.arena), "editor": opts.record_info,
            "reads": reads, "cache": kept.is_some(), "ok": result.is_ok(),
            "events": OBSERVED.with_borrow_mut(std::mem::take),
        });
        let record = format!("{line}\n");
        use std::io::Write as _;
        let mut output = std::fs::OpenOptions::new().append(true).open(DEST).expect("open census");
        assert_eq!(output.write(record.as_bytes()).expect("append census"), record.len());
        (result, kept)"""

def replace(s, old, new):
    assert s.count(old) == 1, old
    return s.replace(old, new)


def plant(work):
    path = Path("crates/antt-elab/src/session/prelude.rs")
    text = path.read_text()
    dest = work / "calls"
    dest.touch(exist_ok=False)
    text = replace(text, "        (prelude(scope, &opts, file, how), kept)",
                   OPEN.replace("DEST", json.dumps(str(dest))))
    for mark, code in [
        ("    let toks = token::lex(PRIM_SRC)", 'gate_phase("parse");'),
        ("    let mut admit = Elaborating::over(", 'gate_phase("setup");'),
        ("    let filed = scoper.file(&cst.file, &mut admit);", 'gate_phase("Prim");'),
        ("    let mut exports = scoper.module_exports(\"Prim\".to_string()).outside();", 'gate_phase("exports");'),
        ("    let derive_exports = {", 'gate_phase("lookup");'),
        ("    let mut seen = crate::hash::Set::new();", 'gate_phase("derive");'),
        ("    let axiom_exports = builtin_module(", 'gate_phase("lookup");'),
        ("    let mut native_exports = vec![", 'gate_phase("natives");'),
        ("    let loaded = |it: &mut &mut BuiltIn|", 'gate_phase(&format!("lookup:{module}"));'),
        ("        return loaded;", '    gate_phase(&format!("loaded:{module}"));'),
        ("    let g = &admit.globals;", 'gate_phase(&format!("text:{module}"));'),
    ]:
        text = replace(text, mark, "    " + code + "\n" + mark)
    path.write_text(text + HELPERS)
    path = Path("tools/par-tests/par_tests.py")
    text = path.read_text()
    mark = '        said = child.stdout.read().decode("utf8", "replace")'
    insert = f"""        with open({str(work / "pids")!r}, "a") as seen:
            print(child.pid, p["name"], sep="\\t", file=seen)
"""
    path.write_text(replace(text, mark, insert + mark))


def summarize(work, out):
    names = {}
    for line in (work / "pids").read_text().splitlines():
        pid, name = line.split("\t", 1)
        assert int(pid) not in names
        names[int(pid)] = name
    by_program = defaultdict(Counter)
    groups = defaultdict(Counter)
    clocks = Counter()
    texts = Counter()
    total = errors = 0
    with (work / "calls").open("rb") as src, gzip.open(out / "calls.jsonl.gz", "wb") as raw:
        for row in src:
            raw.write(row)
            data = json.loads(row)
            total += 1
            name = names.get(data["pid"], "other processes")
            labels = [["registry", "enabled", "added"], ["kernel", "editor", "limits", "arena"], ["path", "build"]]
            fields = []
            for what, extra in zip(("sources", "options", "with-build-and-diagnostics"), labels):
                fields += extra
                key = json.dumps([data[k] for k in fields], separators=(",", ":"))
                groups[what][key] += 1
            c = by_program[name]
            c["calls"] += 1
            c["refused"] += int(not data["ok"])
            c["retries"] += int(not data["reads"])
            events = data["events"]
            assert events[0][0] == "open" and events[-1][0] == "end"
            valid = all(t <= u < 2**64 - 1 for (_, t), (_, u) in zip(events, events[1:]))
            errors += int(not valid)
            for (event, t), (following, u) in zip(events, events[1:]):
                if event == "Prim" or event.startswith(("loaded:", "text:")):
                    c[event] += 1
                    texts[event] += 1
                if valid:
                    label = following if event.startswith("lookup:") and following.startswith("loaded:") else event
                    clocks[label] += u - t
                    c["cpu_ns"] += u - t
    assert total and texts["Prim"]
    print(total, "prelude attempts,", errors, "missing thread clocks")
    print("groups", {k: len(g) for k, g in groups.items()})
    print("Prim and built-in modules", texts)
    print("CPU s by phase", {k: round(v / 1e9, 3) for k, v in clocks.most_common()})
    for name, c in sorted(by_program.items(), key=lambda it: -it[1]["calls"])[:12]:
        print(name, dict(c))
    (out / "counts.json").write_text(json.dumps(dict(groups=groups, programs=by_program, times_ns=clocks,
                                                        attempts=total, counts=texts, no_clock=errors),
                                                indent=2, sort_keys=True) + "\n")
    assert not errors


if __name__ == "__main__":
    action, work, out = sys.argv[1:]
    assert action in ("plant", "read")
    if action == "plant":
        plant(Path(work).resolve())
    else:
        summarize(Path(work).resolve(), Path(out).resolve())
