#!/usr/bin/env python3
"""A trial: the same seeds with the old script and with the new one. Each says how long it took and what came out."""
import sys, time
from collections import Counter
sys.path.insert(0, "tools/ci")
import random_tests, random_tests_before

counted = Counter()
for module in random_tests, random_tests_before:
    def step(command, folder, real=module.step, name=module.__name__):
        start = time.monotonic()
        try:
            return real(command, folder)
        finally:
            what = f"rustc {command[command.index('--crate-name') + 1]}" if command[0] == "rustc" else command[1]
            counted[name, what, "calls"] += 1
            counted[name, what, "s"] += time.monotonic() - start
    module.step = step
total, same = Counter(), 0
for seed in 4000, 4001:
    for number, topic in enumerate([random_tests.PLAIN, *random_tests.TOPICS]):
        results, times = [], []
        both = [random_tests_before, random_tests]
        for module in both if number % 2 else both[::-1]:
            compilers = module.Compilers(sys.argv[1])
            start = time.monotonic()
            found = module.test(compilers, compilers.generate(seed, topic))
            took = time.monotonic() - start
            total[module.__name__] += took
            results.append([found[0], found[1], len(found[2])])
            times.append(f"{module.__name__} {took:.1f} s")
        same += results[0] == results[1]
        print("SAME" if results[0] == results[1] else "OTHER", seed, topic, *times, sum(results[0][0].values()), "comparisons", flush=True)
        if results[0] != results[1]:
            print(*results, sep="\n", flush=True)
print("TIMED", dict(total), "same results:", same)
for key, value in sorted(counted.items()):
    print("STEP", *key, round(value, 1))
