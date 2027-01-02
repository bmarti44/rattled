# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Plants one difference at a time in what a pretended step leaves, and sees that the comparison finds each."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import same

STEP = """
import json, os, sys
from pathlib import Path
form, output = os.environ["NAMES_FORM"], Path(sys.argv[sys.argv.index("--output") + 1])
print("names-form " + form, file=sys.stderr)
at = output if sys.argv[1] == "logic" else Path(f"{output}.cache")
if sys.argv[1] == "logic":
    assert at.is_dir()
else:
    output.write_text("made by a step")
for name in ("A/B.oantt", "link-records", "filed-modules", "carried/sum", "carried/long/A.oantt", "deep/er/still/other"):
    (at / name).parent.mkdir(parents=True, exist_ok=True)
    (at / name).write_text(name)
Path(f"{output}.beside").write_text("beside")
fault, its_form, its_step = json.loads(os.environ["FAULT"])
if (form, sys.argv[1]) == (its_form, its_step):
    exec(fault)
"""
FAULTS = {
    "none": "pass",
    "link-records": "(at / 'link-records').write_text('link-recordz')",
    "filed-modules": "(at / 'filed-modules').write_text('filed-modules ')",
    "carried/sum": "(at / 'carried/sum').write_text('carried/Sum')",
    "a module": "(at / 'A/B.oantt').write_text('A/C.oantt')",
    "deep below": "(at / 'deep/er/still/other').write_text('x')",
    "one more": "(at / 'deep/new').write_text('')",
    "one less": "(at / 'filed-modules').unlink()",
    "an empty folder": "(at / 'deep/empty').mkdir()",
    "a link": "(at / 'link').symlink_to('link-records')",
    "the right to run it": "(at / 'link-records').chmod(0o755)",
    "beside the output": "Path(f'{output}.beside').write_text('Beside')",
    "one more beside it": "Path(f'{output}.more').write_text('')",
}


def tried(fault, form, step):
    with tempfile.TemporaryDirectory() as folder:
        work, out = Path(folder, "work"), Path(folder, "out")
        work.mkdir(), out.mkdir()
        Path(folder, "step.py").write_text(STEP)
        env = {**os.environ, "FAULT": json.dumps([fault, form, step])}
        actions = {
            "logic": (["step.py", "logic", "--output", "x/checked_logic.logic"], env),
            "contracts": (["step.py", "contracts", "--output", "x/core.contracts", "--checked-logic", "x/checked_logic.logic"], env),
        }
        try:
            same.run(sys.executable, folder, actions, work, out, ["logic", "contracts"])
        except SystemExit as error:
            return str(error)
        return "the same"


def main():
    if len(sys.argv) == 4:
        print("RESULT", tried(FAULTS[sys.argv[1]], *sys.argv[2:]))
        return
    for name in FAULTS:
        for form, step in (("buffers", "logic"), ("names", "contracts")):
            said = subprocess.run([sys.executable, "-B", __file__, name, form, step], capture_output=True, text=True)
            result = said.stdout.splitlines()[-1] if said.stdout else said.stderr
            wanted = "RESULT the same" if name == "none" else "RESULT the forms leave different files"
            assert result == wanted, (name, form, step, said.stdout[-2000:], said.stderr[-2000:])
            if name == "none":
                continue
            lines = [line for line in said.stdout.splitlines() if line.startswith("DIFFERENT " + form)]
            assert lines, said.stdout
            print("found:", name, "|", lines[-1][:150])
    print("all planted differences are found")


if __name__ == "__main__":
    main()
