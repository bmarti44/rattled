# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Compare two session sizes on the same generated program as trial 107."""
import shutil
from multiprocessing import get_context
import sys

sys.path.insert(0, "/opt/race")
import race
for it in (race.WORK, race.SAID):
    it.mkdir(parents=True, exist_ok=False)
# The generator releases its memory before any builds start.
with get_context("fork").Pool(1) as pool:
    program = pool.apply(race.written, (race.LINES,))[1]
print(f"Source {program.hash} across {program.lines:,} lines, memory {race.memory_limit()}",flush=True)
for label in ("default", "large", "large", "default"):
    # Generate the same text again. Start without any cache, including the disk cache.
    del program
    shutil.rmtree(race.WORK)
    race.WORK.mkdir()
    with get_context("fork").Pool(1) as pool:
        program = pool.apply(race.written, (race.LINES,))[1]
    if race.CRATES.exists():
        shutil.rmtree(race.CRATES)
    options = () if label == "default" else ("--session-memory=11811160064",)
    runner = race.Rattled(program, options)
    race.samples.clear()
    race.used.clear()
    race.held.clear()
    print("PAIR",label,program.hash,flush=True)
    race.session_block(runner,"--incremental",race.EDITS)
    race.raw()
    del runner
    print((race.SAID/"session--incremental").read_text()[:450],flush=True)
