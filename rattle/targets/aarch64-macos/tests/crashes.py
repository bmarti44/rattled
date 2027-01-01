#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""crashes.py [FOLDER]: prints macOS's reports of the programs that crashed in this job. macos.yml runs it when a job has failed.

No test wants the compiler itself to crash. So its reports come first, with all of its threads, however many others there are, and
go into FOLDER as macOS wrote them.
A crash of a system program that a test uses may come once in many thousand runs, and nothing else says where it was.
Many tests want a program of ours to crash, so those come last. macOS leaves out some, if many crash at once.
"""

import json
import re
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

FOLDERS = (Path.home() / "Library/Logs/DiagnosticReports", Path("/Library/Logs/DiagnosticReports"))
OURS = ("/Users/", "/private/", "/var/")
# macOS names a report after the program and the time, and may put the number of the report in that second behind it, also with
# a dot and zeros in between.
COMPILER = re.compile(r"rattle-\d{4}-\d\d-\d\d-\d{6,}(\.\d+)?\.ips")
SAID = ("procPath", "parentProc", "captureTime", "exception", "termination", "asi", "vmSummary")
AT_MOST = 12
FRAMES = 30


def keep(path, folder):
    try:
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, folder)
    except OSError as error:
        print(f"{path.name}: can't be kept: {error}")


def reports(folder=None):
    """Each crash since the job's checkout, which wrote this file: its report's name and content. The machine has older ones.
    The compiler's are copied into the folder first, so that one which can't be read isn't lost. One that can't be copied is
    still read."""
    began = Path(__file__).stat().st_mtime
    for path in sorted(path for folder in FOLDERS for path in folder.rglob("*.ips")):
        try:
            if path.stat().st_mtime < began:
                continue
            if folder and COMPILER.fullmatch(path.name):
                keep(path, folder)
            said = json.loads(path.read_text(encoding="utf-8", errors="replace").partition("\n")[2])
            if not isinstance(said, dict):
                raise ValueError("it is no object")
        except (OSError, ValueError) as error:
            print(f"{path.name}: can't be read: {error}")
            continue
        if "procPath" in said and "threads" in said:
            yield path.name, said


def show_thread(said, thread, most=None):
    images = said.get("usedImages", [])
    for frame in thread.get("frames", [])[:most]:
        image = images[frame["imageIndex"]].get("name")
        print(f"  {image} {frame.get('symbol', '')} +{frame.get('symbolLocation', frame.get('imageOffset'))}")


def show(name, said):
    print(f"== {name}")
    for key in SAID:
        print(f"{key}: {said.get(key)}")
    show_thread(said, said["threads"][said.get("faultingThread", 0)], FRAMES)


def show_all(name, said):
    """For the compiler: also what lies at the address, the registers, and where each thread was. The program has no symbols, so its
    places are offsets into the file's image."""
    print(f"== {name}, the compiler itself")
    for key in (*SAID, "vmRegionInfo", "instructionByteStream", "usedImages"):
        print(f"{key}: {said.get(key)}")
    crashed = said.get("faultingThread", 0)
    print(f"registers: {said['threads'][crashed].get('threadState')}")
    for number in sorted(range(len(said["threads"])), key=lambda it: it != crashed):
        print(f"thread {number}{', which crashed' if number == crashed else ''}")
        show_thread(said, said["threads"][number])


def show_by_itself(how, name, said):
    """A report of another form than usual must not take the next ones with it."""
    try:
        how(name, said)
    except (AttributeError, IndexError, KeyError, TypeError) as error:
        print(f"{name}: has another form, so this is not all of it: {error!r}")


def main(folder=None):
    time.sleep(20)  # macOS writes them a little later
    found = sorted(reports(folder and Path(folder)), key=lambda it: str(it[1]["procPath"]).startswith(OURS))
    print(f"{len(found)} reports of crashes in this job")
    others = []
    for name, said in found:
        if COMPILER.fullmatch(name):
            show_by_itself(show_all, name, said)
        else:
            others.append((name, said))
    for name, said in others[:AT_MOST]:
        show_by_itself(show, name, said)
    for path, times in Counter(str(said["procPath"]) for _, said in others[AT_MOST:]).items():
        print(f"and {times} of {path}")


if __name__ == "__main__":
    main(*sys.argv[1:])
