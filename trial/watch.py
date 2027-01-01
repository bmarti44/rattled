#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Says every ten seconds how a machine of GitHub's is doing, up to the moment when GitHub loses it.

    watch.py REPOSITORY COMMIT NAME FOLDER AT_MOST < TOKEN

It runs as root beside the job's steps. GitHub keeps no log of a lost machine, so the lines go to check runs on COMMIT, named
"lost-on-aws NAME, sheet N". They are `neutral` from the start, so none stays open. It sends once a minute, and at once if
something looks wrong, as long as it has sends left for that. GitHub allows 1,000 requests an hour for all jobs of the repository.

Several machines start at once and only AT_MOST may go on. Each makes its first check run, waits, and looks how many were earlier.
FOLDER/place then has its place from 1, or 0 if there is none left. FOLDER/stop ends the program, and FOLDER/lines has all lines.

The root disk may become unreadable while this runs. So it loads and locks all that it needs, starts no program, and writes to
FOLDER alone, which has to be in memory. Each question to the kernel has a thread of its own. If one gets no answer, the line says
for how long, and the others go on. A line has:

- memory: what is free and available, and what Bazel's control groups (`inside`) and all else (`outside`) have. Files count too;
- the kernel's own memory, and swap in use, with what went in and out;
- how long at least one task, and all of them, waited for memory and disk since the last line, in percent;
- the copy-on-write disk as the device mapper describes it (512-byte blocks in use/in all, then those of its own table), free
  disk, and how long a read of 4 KiB took that no cache can answer;
- whether AWS says that this is a spot machine, which it may take back at any time, and whether it has given notice of that;
- GitHub's own processes: state, memory, swap. Then how late this program woke that sleeps for a second at a time;
- in every second line: the largest processes, those that can't be interrupted with the place where they wait, the largest slabs.
"""

import contextlib
import ctypes
import fcntl
import http.client
import json
import mmap
import os
import random
import re
import signal
import socket
import ssl
import struct
import sys
import threading
import time
from pathlib import Path

PREFIX = "lost-on-aws "
EVERY = 10  # seconds between two lines
SENT_EVERY = 60  # seconds between two sends if all is well
SETTLES = 20  # seconds until every machine that was earlier can be seen
IN_A_SHEET = 60_000  # characters. A check run has room for 65,535
MOST_SECONDS = 70 * 60
GITHUBS = ("Runner.Listener", "Runner.Worker", "hosted-compute-", "provjobd")
WRONG = re.compile(
    r"device-mapper|snapshot|I/O error|EXT4-fs|\b(hung|blocked for|oom|stalls?)\b|[Oo]ut of memory"
    r"|\bBUG\b|Call Trace|allocation failure"
)
HOST = "api.github.com"
PLAIN = os.environ.get("WATCH_PLAIN")  # a rehearsal's own server, HOST:PORT
ABOUT = os.environ.get("WATCH_ABOUT", "169.254.169.254")  # where AWS tells a machine about itself


def text(path):
    with open(path, encoding="utf-8", errors="replace") as file:
        return file.read()


def numbers(path):
    """The first number of each line by the word before it, as in /proc/meminfo and memory.stat."""
    return {name: int(value) for name, value in re.findall(r"^([\w()]+):?\s+(\d+)", text(path), re.MULTILINE)}


def gib(size):
    return f"{size / 2**30:.2f}"


class Probe(threading.Thread):
    """Asks one question again and again. Whoever reads the answer never waits for it."""

    def __init__(self, name, ask, every=EVERY):
        super().__init__(daemon=True)
        self.title, self.ask, self.every, self.said, self.at = name, ask, every, "-", time.monotonic()
        self.start()

    def run(self):
        while True:
            try:
                self.said = self.ask()
            except Exception as error:  # an answer too, and often the one that matters
                self.said = f"{type(error).__name__} {getattr(error, 'errno', None) or ''}".strip()
            self.at = time.monotonic()
            time.sleep(self.every)

    def silent(self):
        return max(0, time.monotonic() - self.at - self.every)

    def __str__(self):
        late = f" (NO ANSWER for {self.silent():.0f} s)" if self.silent() > 5 else ""
        return f"{self.title} {self.said}{late}"


class Since:
    """By how much counters grew each second since the last look."""

    def __init__(self):
        self.at, self.last = time.monotonic(), {}

    def rates(self, now):
        at, last = self.at, self.last
        self.at, self.last = time.monotonic(), now
        return {key: (value - last.get(key, value)) / max(self.at - at, 0.001) for key, value in now.items()}


class Spot:
    """What AWS says of this machine. It asks for these two answers and for the session token that they need, and for nothing else.
    Only the two answers are ever said. If the service is closed to us, that is the answer, and this doesn't ask again."""

    KIND, NOTICE = "instance-life-cycle", "spot/instance-action"

    def __init__(self):
        self.token, self.kind, self.noticed = "", "", False
        try:
            status, said = self.ask("PUT", "api/token", {"X-aws-ec2-metadata-token-ttl-seconds": "5400"})
            if status == 200:
                self.token = said
                status, said = self.ask("GET", f"meta-data/{self.KIND}", self.key())
                self.kind = re.sub(r"[^\w-]", "", said)[:40] if status == 200 else ""
        except OSError:
            pass

    def key(self):
        return {"X-aws-ec2-metadata-token": self.token}

    def ask(self, method, path, headers):
        connection = http.client.HTTPConnection(ABOUT, timeout=2)
        with contextlib.closing(connection):
            connection.request(method, f"/latest/{path}", headers=headers)
            answer = connection.getresponse()
            return answer.status, answer.read(2000).decode(errors="replace")

    def look(self):
        if not self.kind:
            return "blocked"
        status, said = self.ask("GET", f"meta-data/{self.NOTICE}", self.key())
        self.noticed = status == 200
        if self.noticed:
            said = re.sub(r"[^\w:{}\", .-]", "", said)[:160]
        return f"{self.kind}, {f'NOTICE {said}' if self.noticed else 'no notice' if status == 404 else f'said {status}'}"


class Machine:
    """What the lines say. `alarms` has what looks wrong right now."""

    def __init__(self):
        self.alarms, self.pages, self.waits = {}, Since(), Since()
        self.githubs, self.names, self.late = {}, {}, 0.0
        self.control = None
        self.devices = [text(name).strip() for name in sorted(map(str, Path("/sys/block").glob("dm-*/dm/name")))]
        if self.devices:
            self.control = os.open("/dev/mapper/control", os.O_RDWR)
        # A large file of the root disk, opened now, so that later no path has to be found.
        self.file = os.open(os.path.realpath(sys.executable), os.O_RDONLY | os.O_DIRECT)
        self.blocks, self.page = os.fstat(self.file).st_size // 4096, mmap.mmap(-1, 4096)
        self.root = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        self.find()
        self.spot = Spot()
        threading.Thread(target=self.sleep, daemon=True).start()
        self.short = [
            Probe("memory", self.memory),
            Probe("swap", self.swap),
            Probe("waited", self.waited),
            Probe("cow", self.snapshot),
            Probe("disk", self.disk),
            Probe("AWS", self.spot.look),
            Probe("GitHub's", self.agent),
        ]
        self.long = [Probe("largest", self.find, 2 * EVERY), Probe("slabs", self.slabs, 2 * EVERY)]

    def alarm(self, what, is_wrong):
        if is_wrong:
            self.alarms[what] = time.monotonic()
        else:
            self.alarms.pop(what, None)

    def memory(self):
        now = {name: kib * 1024 for name, kib in numbers("/proc/meminfo").items()}
        inside, held, files, names = 0, 0, 0, []
        for group in Path("/sys/fs/cgroup/system.slice").glob("rattled-*.scope"):
            with contextlib.suppress(OSError):  # it has ended
                size, stat = int(text(group / "memory.current")), numbers(group / "memory.stat")
                inside, held, files = inside + size, held + stat.get("kernel", 0), files + stat.get("file", 0)
                names.append(re.sub(r"rattled-|-\d+\.scope", "", group.name))
        outside = now["MemTotal"] - now["MemFree"] - inside
        cached = now["Cached"] + now["Buffers"] - files
        self.alarm("memory", now["MemAvailable"] < 0.7 * 2**30)
        return (
            f"free {gib(now['MemFree'])} available {gib(now['MemAvailable'])}, inside {gib(inside)} (files {gib(files)}, kernel "
            f"{gib(held)}; {' '.join(names) or 'none'}), outside {gib(outside)} (files {gib(cached)}), kernel in all: slab "
            f"{gib(now['SUnreclaim'])}+{gib(now['SReclaimable'])} stacks {gib(now['KernelStack'])} tables {gib(now['PageTables'])}"
            f", to write {gib(now['Dirty'] + now['Writeback'])}"
        )

    def swap(self):
        now, rate = numbers("/proc/meminfo"), self.pages.rates(numbers("/proc/vmstat"))
        stalls = sum(value for name, value in rate.items() if name.startswith("allocstall"))
        return (
            f"{gib((now['SwapTotal'] - now['SwapFree']) * 1024)} in {rate['pswpin'] / 256:.1f} out {rate['pswpout'] / 256:.1f}"
            f" MiB/s, {rate['pgmajfault']:.0f} faults/s, {stalls:.0f} stalls/s"
        )

    def waited(self):
        now = {}
        for what in ("memory", "io", "cpu"):
            for how, micros in re.findall(r"^(some|full) .*total=(\d+)$", text(f"/proc/pressure/{what}"), re.MULTILINE):
                now[what, how] = int(micros) / 1e4  # so that its rate is a percentage
        rate = self.waits.rates(now)
        self.alarm("waits", rate["memory", "full"] > 50)
        one = {key: f"{min(value, 100):.0f}" for key, value in rate.items()}
        memory, disk = (f"{one[what, 'some']}/{one[what, 'full']}" for what in ("memory", "io"))
        return f"% memory {memory} disk {disk} processor {one['cpu', 'some']}"

    def snapshot(self):
        """`dmsetup status --noflush`, asked of the kernel itself, since no program may start once the disk is gone."""
        said = []
        for name in self.devices:
            size, start = 16384, 312
            # version, data_size, data_start, target_count, open_count, flags, event_nr, padding, dev, name, uuid
            head = struct.pack("=3I3IiIIIQ128s129s7x", 4, 0, 0, size, start, 0, 0, 1 << 11, 0, 0, 0, name.encode(), b"")
            answer = bytearray(head.ljust(size, b"\0"))
            fcntl.ioctl(self.control, 0xC138FD0C, answer)  # DM_TABLE_STATUS
            start, count = struct.unpack_from("=II", answer, 16)
            if count:
                kind = answer[start + 24 : start + 40].split(b"\0")[0].decode()
                state = answer[start + 40 :].split(b"\0")[0].decode(errors="replace")
                said.append(f"{name} {kind} {state}")
                if kind.startswith("snapshot") and kind != "snapshot-origin":
                    self.alarm("snapshot", not re.match(r"\d+/\d+ \d+$", state))
        return "; ".join(said) or "none"

    def disk(self):
        space = os.fstatvfs(self.root)
        began = time.monotonic()
        os.preadv(self.file, [self.page], 4096 * random.randrange(self.blocks))
        return f"{gib(space.f_bavail * space.f_frsize)} free, read in {1000 * (time.monotonic() - began):.1f} ms"

    def agent(self):
        said, lost = [], False
        for process, name in sorted(self.githubs.items()):
            try:
                status = text(f"/proc/{process}/status")
            except (FileNotFoundError, ProcessLookupError):
                lost = lost or name.startswith(("Runner.Listener", "hosted-compute-"))  # the others may end
                said.append(f"{name} GONE")
                continue
            kib = {key: int(value) * 1024 for key, value in re.findall(r"^(VmRSS|VmSwap):\s+(\d+)", status, re.MULTILINE)}
            state = (re.search(r"^State:\s+(\w)", status, re.MULTILINE) or " ?")[1]
            said.append(f"{name} {state} {gib(kib.get('VmRSS', 0))}+{gib(kib.get('VmSwap', 0))}")
        self.alarm("agent", lost)
        return ", ".join(said) or "none found"

    def find(self):
        """Every process. A command line is read once, when the process is new, since the kernel may keep us waiting for it."""
        found, stuck, seen = [], {}, {}
        for folder in Path("/proc").glob("[0-9]*"):
            try:
                process, status = int(folder.name), text(folder / "status")
                name = (re.search(r"^Name:\s+(.*)$", status, re.MULTILINE) or " ?")[1]
                if re.search(r"^State:\s+D", status, re.MULTILINE):
                    where = f"{name} in {text(folder / 'wchan') or '?'}"
                    stuck[where] = stuck.get(where, 0) + 1
                if name.startswith(GITHUBS) and process not in self.githubs:
                    self.githubs[process] = name
                kib = re.findall(r"^(?:VmRSS|VmSwap):\s+(\d+)", status, re.MULTILINE)
                if not kib:
                    continue  # one of the kernel's own
                seen[process] = self.names.get(process) or self.crate(folder, name)
                found.append((sum(map(int, kib)) * 1024, seen[process]))
            except OSError:
                continue  # it has ended
        self.names = seen
        largest = ", ".join(f"{gib(size)} {name}" for size, name in sorted(found, reverse=True)[:6])
        held = ", ".join(f"{count} {name}" for name, count in sorted(stuck.items(), key=lambda it: -it[1])[:6])
        return f"of {len(found)}: {largest} | can't be interrupted: {held or 'none'}"

    def crate(self, folder, name):
        """Only the step and the crate, since a command line can hold anything."""
        if name not in ("rattle", "antt"):
            return re.sub(r"[^\w.()+ -]", "", name)
        words = text(folder / "cmdline").split("\0")
        crate = words[words.index("--crate-name") + 1] if "--crate-name" in words[:-1] else ""
        step = words[1] if len(words) > 1 and words[1].isalpha() else ""
        return " ".join(re.sub(r"[^\w-]", "", it)[:40] for it in (name, step, crate) if it)

    def slabs(self):
        rows = [line.split() for line in text("/proc/slabinfo").splitlines()[2:]]
        sizes = sorted(((int(row[2]) * int(row[3]), row[0]) for row in rows), reverse=True)
        return ", ".join(f"{size / 2**20:.0f} {name}" for size, name in sizes[:5]) + " MiB"

    def sleep(self):
        while True:
            began = time.monotonic()
            time.sleep(1)
            self.late = max(self.late, time.monotonic() - began - 1)

    def line(self, with_all):
        late, self.late = self.late, 0.0
        self.alarm("late", late > 1)
        self.alarm("notice", self.spot.noticed)
        probes = self.short + (self.long if with_all else [])
        self.alarm("silent", any(probe.silent() > 5 for probe in self.short + self.long))
        return " | ".join([time.strftime("%H:%M:%S", time.gmtime()), *map(str, probes), f"woke late by {1000 * late:.0f} ms"])


class Kernel:
    """The kernel's warnings from now on, and all else that names a disk or a lack of memory."""

    def __init__(self):
        self.lines, self.is_wrong = [], False
        self.file = os.open("/dev/kmsg", os.O_RDONLY)
        os.lseek(self.file, 0, os.SEEK_END)
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        while True:
            try:
                head, _, said = os.read(self.file, 8192).decode(errors="replace").partition(";")
            except BrokenPipeError:  # more came than the kernel keeps
                head, said = "4", "some messages were overwritten"
            said, wrong = said.partition("\n")[0], False
            if int(head.partition(",")[0]) & 7 <= 4 or (wrong := bool(WRONG.search(said))):
                self.lines.append(said[:250])
                self.is_wrong = self.is_wrong or wrong or bool(WRONG.search(said))

    def next(self):
        found, self.lines = self.lines, []
        was_wrong, self.is_wrong = self.is_wrong, False
        return found[:12] + ([f"and {len(found) - 12} more"] if len(found) > 12 else []), was_wrong


class GitHub:
    """Requests to GitHub's API. The addresses are looked up once, since that reads files."""

    def __init__(self, token, repository):
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "trial",
        }
        self.repository, self.left = repository, 1000
        self.host, self.port = PLAIN.split(":") if PLAIN else (HOST, 443)
        self.context, self.addresses = None if PLAIN else ssl.create_default_context(), []
        self.look_up()

    def look_up(self):
        found = socket.getaddrinfo(self.host, int(self.port), socket.AF_INET, socket.SOCK_STREAM)
        self.addresses = [it[4] for it in found]

    def connect(self):
        for address in self.addresses:
            with contextlib.suppress(OSError):
                return socket.create_connection(address, timeout=15)
        self.look_up()
        return socket.create_connection(self.addresses[0], timeout=15)

    def ask(self, method, place, body=None):
        plain = self.connect()
        with plain if PLAIN else self.context.wrap_socket(plain, server_hostname=HOST) as way:
            way.settimeout(15)
            connection = http.client.HTTPConnection(self.host)
            connection.sock = way
            words = json.dumps(body).encode() if body else None
            connection.request(method, f"/repos/{self.repository}/{place}", words, self.headers)
            answer = connection.getresponse()
            self.left = int(answer.headers.get("X-RateLimit-Remaining") or self.left)
            said = answer.read()
            if answer.status >= 300:
                raise OSError(answer.status, f"GitHub said {answer.status}")
            return json.loads(said)


class Record:
    """All lines, in sheets of one check run each, and the thread that sends them."""

    def __init__(self, github, commit, name):
        self.github, self.commit, self.name, self.began = github, commit, name, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.sheets, self.wake, self.said, self.extra, self.sent = [[]], threading.Event(), "nothing sent yet", 0, 0.0
        self.ids, self.whole, self.started, self.known = [None], [False], time.monotonic(), set()

    def add(self, line):
        if sum(map(len, self.sheets[-1])) + len(self.sheets[-1]) + len(line) > IN_A_SHEET:
            self.sheets.append([])
            self.ids.append(None)
            self.whole.append(False)
        self.sheets[-1].append(line)

    def send(self):
        """Sends each sheet that GitHub doesn't have as it is. If that fails, the next send has all its lines again."""
        began = time.monotonic()
        try:
            for at in range(len(self.sheets)):
                if self.whole[at]:
                    continue
                is_last, title = at == len(self.sheets) - 1, f"{PREFIX}{self.name}, sheet {at + 1}"
                said = "```\n" + "\n".join(self.sheets[at]) + "\n```"
                body = {"output": {"title": title, "summary": "trial/watch.py explains the lines.", "text": said}}
                if self.ids[at]:
                    self.github.ask("PATCH", f"check-runs/{self.ids[at]}", body)
                else:
                    body |= {"name": title, "head_sha": self.commit, "started_at": self.began}
                    body |= {"status": "completed", "conclusion": "neutral"}
                    self.ids[at] = int(self.github.ask("POST", "check-runs", body)["id"])
                self.whole[at] = not is_last
            self.said = f"sent in {1000 * (time.monotonic() - began):.0f} ms, {self.github.left} requests left"
            return True
        except Exception as error:
            self.said = (
                f"NOT sent after {time.monotonic() - began:.0f} s: {type(error).__name__} {getattr(error, 'errno', None) or ''}"
            )
            return False
        finally:
            self.sent = time.monotonic()

    def run(self):
        while True:
            self.wake.wait()
            self.wake.clear()
            self.send()

    def may_send(self, alarms):
        """Once a minute. At once for each kind of alarm when it first comes, and for all of them together twice more and then once
        in ten minutes. Always if AWS has given notice. Nine machines stay at about 500 writes an hour so, above which GitHub may
        refuse them."""
        waited, new = time.monotonic() - self.sent, set(alarms) - self.known
        self.known |= new
        if "notice" in alarms or waited >= (SENT_EVERY if self.github.left > 300 else 3 * SENT_EVERY):
            return True
        if new or (alarms and self.github.left > 300 and self.extra < 2 + (time.monotonic() - self.started) // 600):
            self.extra += not new
            return True
        return False

    def place(self, at_most):
        """The place of this machine among those that have a check run. All wait long enough to see each earlier one."""
        for _ in range(5):
            if self.send():
                break
            time.sleep(5)
        else:
            raise SystemExit(f"error: {self.said}. Without a record this machine has nothing to do here")
        time.sleep(SETTLES)
        found, page = [], 1
        while True:
            runs = self.github.ask("GET", f"commits/{self.commit}/check-runs?filter=all&per_page=100&page={page}")["check_runs"]
            found += [
                (it["started_at"], it["name"]) for it in runs if it["name"].startswith(PREFIX) and it["name"].endswith("sheet 1")
            ]
            if len(runs) < 100:
                break
            page += 1
        place = sorted(found).index((self.began, f"{PREFIX}{self.name}, sheet 1")) + 1
        return place if place <= at_most else 0


def lock():
    """Keeps this program in memory, and out of reach of the kernel's memory killer."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.mallopt(-8, 2)  # two arenas, or each thread would lock one of its own
    if libc.mlockall(3):  # all that is mapped now and later, the program's own files too
        raise OSError(ctypes.get_errno(), "can't lock the memory")
    with open("/proc/self/oom_score_adj", "w", encoding="ascii") as file:
        file.write("-1000")


def main(repository, commit, name, folder, at_most):
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    threading.stack_size(512 * 1024)
    folder, began = Path(folder), time.monotonic()
    record = Record(GitHub(sys.stdin.read().strip(), repository), commit, name)
    record.add(f"{name}: a line every {EVERY} s, sent every {SENT_EVERY} s. The times are UTC")
    place = record.place(int(at_most))
    record.add(f"place {place} of {at_most}")
    if place:
        lock()
        machine, kernel = Machine(), Kernel()
        threading.Thread(target=record.run, daemon=True).start()
        own = numbers("/proc/self/status")
        record.add(f"this program has {own['VmRSS'] / 1024:.0f} MiB, {own['VmLck'] / 1024:.0f} of them locked")
    (folder / "place").write_text(f"{place}\n", encoding="ascii")
    count, stop = 0, f"{folder}/stop"
    while place and time.monotonic() - began < MOST_SECONDS:
        until = time.monotonic() + EVERY
        while (left := until - time.monotonic()) > 0 and not os.path.exists(stop):
            time.sleep(min(left, 1))
        count += 1
        record.add(f"{machine.line(count % 2 == 0)} | {record.said}")
        said, is_wrong = kernel.next()
        for line in said:
            record.add(f"[kernel] {line}")
        if os.path.exists(stop):
            break
        alarms = [*machine.alarms, *(["kernel"] if is_wrong else [])]
        if alarms:
            record.add(f"ALARM: {', '.join(alarms)}")
        if record.may_send(alarms):
            record.wake.set()
    record.add("ended")
    (folder / "lines").write_text("\n".join(line for sheet in record.sheets for line in sheet) + "\n", encoding="utf-8")
    for _ in range(3):
        if record.send():
            break
        time.sleep(3)
    print(record.said)


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    main(*sys.argv[1:])
