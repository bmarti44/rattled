"""busy.py OUT: each second, the time, how many processors did something, how many waited for the disk, and the memory in use."""
import sys, time
def look():
    own = list(map(int, open("/proc/stat").readline().split()[1:]))
    kib = {it.split(":")[0]: int(it.split()[1]) for it in open("/proc/meminfo")}
    return own, (kib["MemTotal"] - kib["MemAvailable"]) / 2**20
last, _ = look()
with open(sys.argv[1], "w", buffering=1) as out:
    while True:
        time.sleep(1)
        now, gib = look()
        passed = [b - a for a, b in zip(last, now)]
        last = now
        print(time.strftime("%H:%M:%S", time.gmtime()), round((sum(passed[:8]) - passed[3] - passed[4]) / 100, 2), round(passed[4] / 100, 2), round(gib, 2), file=out)
