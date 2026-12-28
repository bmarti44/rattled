#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Prints macOS's reports of the programs that crashed in this job. macos.yml runs it when a job has failed.

A crash of a system program that a test uses may come once in many thousand runs, and nothing else says where it was.
Many tests want a program of ours to crash, so those come last. macOS leaves out some, if many crash at once.
"""

import json
import time
from collections import Counter
from pathlib import Path

FOLDERS = (Path.home() / "Library/Logs/DiagnosticReports", Path("/Library/Logs/DiagnosticReports"))
OURS = ("/Users/", "/private/", "/var/")
SAID = ("procPath", "parentProc", "captureTime", "exception", "termination", "asi", "vmSummary")
AT_MOST = 12
FRAMES = 30


def reports():
    """Each crash since the job's checkout, which wrote this file: its report's name and content. The machine has older ones."""
    began = Path(__file__).stat().st_mtime
    for path in sorted(path for folder in FOLDERS for path in folder.rglob("*.ips")):
        try:
            if path.stat().st_mtime < began:
                continue
            said = json.loads(path.read_text(encoding="utf-8", errors="replace").partition("\n")[2])
        except (OSError, ValueError) as error:
            print(f"{path.name}: can't be read: {error}")
            continue
        if "procPath" in said and "threads" in said:
            yield path.name, said


def show(name, said):
    print(f"== {name}")
    for key in SAID:
        print(f"{key}: {said.get(key)}")
    images = said.get("usedImages", [])
    for frame in said["threads"][said.get("faultingThread", 0)].get("frames", [])[:FRAMES]:
        image = images[frame["imageIndex"]].get("name")
        print(f"  {image} {frame.get('symbol', '')} +{frame.get('symbolLocation', frame.get('imageOffset'))}")


if __name__ == "__main__":
    time.sleep(20)  # macOS writes them a little later
    found = sorted(reports(), key=lambda it: it[1]["procPath"].startswith(OURS))
    print(f"{len(found)} reports of crashes in this job")
    for name, said in found[:AT_MOST]:
        show(name, said)
    for path, times in Counter(said["procPath"] for _, said in found[AT_MOST:]).items():
        print(f"and {times} of {path}")
