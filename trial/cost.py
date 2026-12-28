"""What a look at all processes costs, in processor time of the thread that takes it."""
import os, statistics, subprocess, sys, time
sys.path.insert(0, "tools/ci")
import measure
started = []
print(os.cpu_count(), "processors", flush=True)
for wanted in (0, 500, 1000, 2000, 4000, 8000):
    while len(started) < wanted:  # as long a command line as a step of Bazel's
        started.append(subprocess.Popen(["sleep", "infinity"] if len(started) % 2 else ["bash", "-c", "sleep infinity; :", *["bazel-out/k8-fastbuild/bin/library/core/core.theorem"] * 60]))
    time.sleep(3)
    there = sum(name.isdigit() for name in os.listdir("/proc")); times = []
    for _ in range(20):
        a = time.thread_time(); found = measure.processes(); times.append(time.thread_time() - a)
    m = statistics.median(times)
    print(f"{there} in /proc, {len(found)} with memory: median {m*1000:.1f} ms, most {max(times)*1000:.1f} ms; every 5 s that is {m/5*100:.2f}% of a processor; the limit makes it one look in {max(5, 100*m):.0f} s", flush=True)
for p in started: p.kill()
