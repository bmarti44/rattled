"""trace.py PID OUT: what a process holds, each 0.3 ms until it ends. It writes down the levels where it stays, and how the
highest sum that was seen compares with the peak that the system gives."""
import ctypes, re, sys, time
pid, out = sys.argv[1:]
if sys.platform == "linux":
    def look():
        found = dict(re.findall(r"^(VmHWM|VmRSS|RssAnon|RssFile):\s+(\d+) kB", open(f"/proc/{pid}/status").read(), re.M))
        return [int(found[it]) * 1024 for it in ("VmRSS", "RssAnon", "RssFile", "VmHWM")]
else:
    system, info = ctypes.CDLL("/usr/lib/libproc.dylib"), (ctypes.c_uint64 * 40)()
    def look():
        if system.proc_pid_rusage(int(pid), 4, ctypes.byref(info)) != 0:
            raise OSError
        return [info[9], info[9], 0, info[30]]
seen, began = [], time.monotonic()
try:
    while True:
        seen.append([time.monotonic() - began, *look()])
        time.sleep(0.0003)
except (OSError, KeyError):
    pass
levels, mib = [], 1 / 2**20
for at, held, anon, file, _ in seen:
    if levels and abs(levels[-1][2] - held) < 2 << 20:
        levels[-1][1] = at
    else:
        levels.append([at, at, held, anon, file])
with open(out, "w") as file_out:
    for start, end, held, anon, file in levels:
        if end - start > 0.003:
            print(f"  {start * 1000:8.1f} ms for {(end - start) * 1000:7.1f} ms: {held * mib:6.1f} MiB, "
                  f"{anon * mib:6.1f} of its own and {file * mib:5.1f} of files", file=file_out)
    most, peak = max(it[1] for it in seen), max(it[4] for it in seen)
    print(f"  {len(seen)} readings, the highest {most * mib:.2f} MiB; the system's peak {peak * mib:.2f} MiB, "
          f"{(peak - most) / 1024:+.0f} KiB", file=file_out)
