"""sample.py FILE: each second, what the processors did, the free memory, and what each rustc has used."""
import json, os, sys, time

interesting = {"rustc", "rust-lld", "ld.lld", "antt", "cargo"}


def programs():
    found = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/stat") as file:
                text = file.read()
            comm = text[text.index("(") + 1 : text.rindex(")")]
            if comm not in interesting and not comm.startswith(("opt ", "lto", "cgu")):
                continue
            words = text[text.rindex(")") + 2 :].split()
            with open(f"/proc/{pid}/cmdline", "rb") as file:
                line = file.read().split(b"\0")
            crate = line[line.index(b"--crate-name") + 1].decode() if b"--crate-name" in line else ""
            found.append([int(pid), comm, crate, int(words[11]) + int(words[12]), int(words[17])])
        except (OSError, ValueError):
            pass
    return found


with open(sys.argv[1], "a", buffering=1) as out:
    while True:
        with open("/proc/stat") as file:
            cpu = [int(word) for word in file.readline().split()[1:9]]
        with open("/proc/meminfo") as file:
            free = {line.split(":")[0]: int(line.split()[1]) for line in file}
        out.write(json.dumps({"t": round(time.time(), 2), "cpu": cpu, "free": free["MemAvailable"], "swap": free["SwapTotal"] - free["SwapFree"], "p": programs()}) + "\n")
        time.sleep(1)
