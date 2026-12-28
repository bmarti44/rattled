#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Runs two programs of rattle/tests/load for a long time, and checks what they answer.

    tools/ci/load.py MINUTES SERVICE WORDS

SERVICE keeps texts under keys and answers over TCP. Eight clients send it right and broken requests, cut anywhere, and
compare each reply with a model of their own. They come and go, and some vanish. WORDS counts the words of one text with
1 to 8 threads, and compares each count with that of a simple loop of its own. Python counts them once, and compares that
with the simple loop. Both have to last to the end. The most memory, threads and open files that
each one took early on, once it had warmed up, set its limits for the rest.
"""

import collections
import contextlib
import os
import random
import re
import socket
import subprocess
import sys
import threading
import time

PORT, CLIENTS = 7117, 8
EVERY = 10  # seconds between two samples, or fewer in a short run
KEYS = 60  # so few for each client that memory has to level off
BROKEN = [
    (b"\n", "ERR unknown command"),
    (b"get a\n", "ERR unknown command"),
    (b"COUNT 1\n", "ERR unknown command"),
    (b"QUIT now\n", "ERR unknown command"),
    (b"GET\n", "ERR unknown command"),
    (b"GET \n", "ERR no key"),
    (b"SET  a\n", "ERR no key"),
    (b"GET a b\n", "ERR space in key"),
    (b"SET a\n", "ERR no value"),
    (b"DEL " + b"k" * 1001 + b"\n", "ERR key too long"),
    (b"SET a " + b"v" * 1001 + b"\n", "ERR value too long"),
    (b"SET a \xff\xfe\n", "ERR not text"),
    (b"SET a " + b"v" * 9000 + b"\n", "ERR line too long"),
]


class Client:
    """One client. Nobody else uses its keys, so it knows what each reply has to be."""

    def __init__(self, number, end, wrong):
        self.name, self.end, self.wrong = f"k{number}", end, wrong
        self.random, self.model, self.requests = random.Random(number), {}, 0

    def request(self):
        """The bytes of one request, and the reply that has to come."""
        pick, key = self.random, f"{self.name}-{self.random.randrange(KEYS)}"
        if key.endswith("7"):
            key = f"ключ-{key}"
        elif key.endswith("-8"):
            key = key.ljust(1000, "x")
        kind = pick.randrange(20)
        if kind < 7:
            value = pick.choice([f"value {pick.random()}", f"{pick.random()}", "", "  spaces  stay  ", "v" * pick.randrange(1001)])
            self.model[key] = value
            return f"SET {key} {value}\n".encode(), "OK"
        if kind < 13:
            return f"GET {key}\n".encode(), f"VALUE {self.model[key]}" if key in self.model else "NONE"
        if kind < 16:
            return f"DEL {key}\n".encode(), "NONE" if self.model.pop(key, None) is None else "OK"
        return pick.choice(BROKEN)

    def talk(self):
        """One connection, with some batches of requests."""
        pick = self.random
        with socket.create_connection(("127.0.0.1", PORT), timeout=60) as line, line.makefile("rb") as replies:
            line.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            for _ in range(pick.randrange(1, 60)):
                batch = [self.request() for _ in range(pick.randrange(1, 26))]
                rest = b"".join(it for it, _ in batch)
                while rest:
                    size = pick.choice([len(rest), pick.randrange(1, 200)])
                    line.sendall(rest[:size])
                    rest = rest[size:]
                for sent, expected in batch:
                    got = replies.readline()
                    self.requests += 1
                    if got != expected.encode() + b"\n":
                        self.wrong.append(f"{self.name}: {sent[:80]!r} got {got[:80]!r} and not {expected[:80]!r}")
                        return

    def vanish(self):
        """Goes away within a line, or with replies unread. Neither may change what the service keeps."""
        with contextlib.suppress(ConnectionError), socket.create_connection(("127.0.0.1", PORT), timeout=60) as line:
            line.sendall(self.random.choice([b"SET half-a-line and then", b"GET nobody-has-this\n" * 2000]))

    def run(self):
        try:
            while time.monotonic() < self.end and not self.wrong:
                self.talk()
                if self.random.randrange(4) == 0:
                    self.vanish()
        except OSError as error:
            self.wrong.append(f"{self.name}: {error!r}")


def look(pid):
    """Its memory in KiB, its threads and its open files."""
    with open(f"/proc/{pid}/status", encoding="ascii") as file:
        said = dict(line.split(":", 1) for line in file)
    return int(said["VmRSS"].split()[0]), int(said["Threads"]), len(os.listdir(f"/proc/{pid}/fd"))


def limits(samples):
    """What the rest of the run may take, from the samples of its beginning."""
    memory, threads, files = (max(it) for it in zip(*samples))
    return memory * 5 // 4 + 16 * 1024, threads + 16, files + 16


def watch(name, process, start, seconds, wrong):
    """Samples a program to the end, and says what is over its limit."""
    first, last = min(300, seconds / 4), min(600, seconds / 2)
    early, most, limit, said = [], (0, 0, 0), None, 0
    while (now := time.monotonic() - start) < seconds and not wrong:
        try:
            if process.poll() is not None:
                raise ProcessLookupError
            sample = look(process.pid)
        except (OSError, KeyError):  # one that has just ended has no memory
            wrong.append(f"{name} ended after {now:.0f} s, with status {process.poll()}")
            return
        most = tuple(map(max, most, sample))
        if first <= now < last:
            early.append(sample)
        elif now >= last:
            if limit is None:
                if not early:
                    wrong.append(f"{name}: no sample from its beginning")
                    return
                limit = limits(early)
                print(f"{name}: at most {limit} from now on (KiB of memory, threads, open files)", flush=True)
            if any(it > most_allowed for it, most_allowed in zip(sample, limit)):
                wrong.append(f"{name}: {sample} after {now:.0f} s is over the limit {limit}")
        if now >= said:
            print(f"{name}: {sample} after {now / 60:.0f} minutes", flush=True)
            said += 1800
        time.sleep(min(EVERY, seconds / 60))
    print(f"{name}: the most was {most}", flush=True)
    if limit is None and not wrong:
        wrong.append(f"{name}: it never had a limit")


def text_of_words(size=50_000_000):
    """The text that `make_text` in rattle/tests/load/words/src/show.rt makes."""
    state, text, mask = 42, bytearray(), (1 << 64) - 1

    def draw():
        nonlocal state
        state = (state * 6364136223846793005 + 1442695040888963407) & mask
        return state >> 33

    ends = {0: b".\n", 1: b", ", 2: b" - 1984 ", 3: "é".encode()}
    words = {}
    while len(text) < size:
        number = (draw() % 5000) * (draw() % 5000) // 5000
        if number not in words:
            letters, word = number * 2654435761 + 12345, bytearray()
            for _ in range(1 + number % 11):
                word.append((65 if letters % 64 == 0 else 97) + letters % 26)
                letters = letters // 26 + number
            words[number] = bytes(word)
        text += words[number] + ends.get(draw() % 16, b" ")
    return bytes(text)


def check_words(lines, wrong):
    """Reads what `words` prints, and gives how often it counted."""
    found, rounds, ended = {}, 0, False
    for line in lines:
        kind = line.split()
        if kind[0] == "word":
            found[kind[1]] = int(kind[2])
        elif re.fullmatch(r"[1-8] threads, same: true, left: 0\n", line):
            rounds += 1
        elif line == "the end\n":
            ended = True
        elif line != "small texts: 0 runs differ from the simple loop\n":
            wrong.append(f"words says: {line!r}")
    right = collections.Counter(it.decode() for it in re.findall(rb"[A-Za-z]+", text_of_words()))
    if found != right:
        wrong.append(f"words found {len(found)} words, {sum(found.values())} in all, and Python {len(right)} and {right.total()}")
    if not ended or not rounds:
        wrong.append(f"words counted {rounds} times" + ("" if ended else " and didn't come to its end"))
    return rounds


def count_is(expected):
    with socket.create_connection(("127.0.0.1", PORT), timeout=60) as line, line.makefile("rb") as replies:
        line.sendall(b"COUNT\nQUIT\nGET never-answered\n")
        said = replies.read()
    return [] if said == f"COUNT {expected}\nBYE\n".encode() else [f"at the end it says {said!r}, and {expected} keys are right"]


def main(minutes, service, words):
    seconds, wrong = float(minutes) * 60, []
    # Otherwise a thread that dies here would end its checks, and nothing would say so.
    threading.excepthook = lambda it: wrong.append(f"{it.thread.name} died: {it.exc_value!r}")
    start = time.monotonic()
    with open("words.txt", "w+", encoding="utf-8") as said:
        serving = subprocess.Popen([service, str(PORT)])
        counting = subprocess.Popen([words, str(int(seconds) + 60)], stdout=said)  # it has to outlast the samples
        try:
            time.sleep(2)
            clients = [Client(number, start + seconds, wrong) for number in range(CLIENTS)]
            running = [threading.Thread(target=it.run) for it in clients]
            programs = [("service", serving), ("words", counting)]
            running += [threading.Thread(target=watch, args=(*it, start, seconds, wrong)) for it in programs]
            for it in running:
                it.start()
            for it in running:
                it.join()
            print(f"service: {sum(it.requests for it in clients)} requests, each reply compared")
            if not wrong:
                wrong += count_is(sum(len(it.model) for it in clients))
            if not wrong and (status := counting.wait(timeout=300)) != 0:
                wrong.append(f"words ended with status {status}")
            if not wrong:
                said.seek(0)
                print(f"words: counted {check_words(said, wrong)} times")
            if serving.poll() is not None:
                wrong.append(f"the service ended with status {serving.poll()}")
        except (OSError, subprocess.TimeoutExpired) as error:
            wrong.append(repr(error))
        finally:
            for it in (serving, counting):
                it.kill()
                it.wait()
    for it in wrong[:20]:
        print(f"WRONG: {it}")
    return 1 if wrong else 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
