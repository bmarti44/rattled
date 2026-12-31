"""peaks.py FILE: the most memory that each verdict step had, by the kernel's own count, until it gets a SIGTERM."""

# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
import json
import re
import signal
import sys
import time
from pathlib import Path

found, ended = {}, []
signal.signal(signal.SIGTERM, lambda *_: ended.append(1))
while not ended:
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            words = (folder / "cmdline").read_bytes().split(b"\0")
            if len(words) < 5 or words[1] != b"verdict" or not words[0].endswith(b"/rattle"):
                continue
            [kib] = re.findall(r"^VmHWM:\s+(\d+)", (folder / "status").read_text(), re.MULTILINE)
        except (OSError, ValueError):
            continue
        name = words[words.index(b"--output") + 1].decode()
        old = found.get(name, [0, 0])
        found[name] = [max(old[0], int(kib)), words.count(b"--each")]
    time.sleep(0.25)
Path(sys.argv[1]).write_text(json.dumps(found))
