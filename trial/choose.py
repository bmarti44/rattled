import sys
sys.path.insert(0, "rattle/targets/aarch64-linux/tests")
import compile as c
targets = ["//targets/aarch64-linux/tests/...", "//tests/..."]
every = c.rules(f'kind("_test rule$", set({" ".join(targets)}))')
tests = {n: t for n, t in every.items() if c.programs_of(t) is not None}
labels = {l for t in tests.values() for l in c.programs_of(t)}
below = c.rules(f"deps(set({' '.join(labels)})) intersect //...")
programs = {l: below[l] for l in labels if l in below}
chosen, refused = c.choose(tests, programs)
print("CHOSEN", len(chosen))
known = c.missing()
for n, why in sorted(refused.items()):
    if why != c.TWIN: print("LEFT", n, "|", why)
for n, why in sorted(known.items()):
    if n in chosen: print("NOW", n, "|", why)
    elif n not in refused: print("GONE", n, "|", why)
    elif refused[n] == c.TWIN: print("TWIN", n, "|", why)
