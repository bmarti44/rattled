"""sample.py FILE: until it is ended, looks 5 times a second at the machine's memory, and writes the peaks."""
import json, signal, sys, time
peak = {"used": 0, "huge": 0, "swap": 0}
going = True
def stop(*_):
    global going
    going = False
signal.signal(signal.SIGTERM, stop)
while going:
    kib = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
    now = {"used": kib["MemTotal"] - kib["MemAvailable"], "huge": kib["AnonHugePages"], "swap": kib["SwapTotal"] - kib["SwapFree"]}
    peak = {k: max(peak[k], now[k]) for k in peak}
    time.sleep(0.2)
json.dump(peak, open(sys.argv[1], "w"))
