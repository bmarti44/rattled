# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Trial only. Each checkout has its own compiler and Bazel outputs. Run ABBA on one ordinary runner."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path.cwd()
OUT = ROOT / 'steps-results'
FLAGS = ['--jobs=4', '--symlink_prefix=bazel-', '--define=checked=off', '--define=proof_times=on', '--nocache_test_results',
         '--//bazel:rattle=//:bootstrapped', '--noshow_progress']
SMALL = ['//tests/language/local_items:local_items.baseline_test', '//tests/runner/halves:halves_test', '//tests/runner/halves:halves',
         '//tests/library/errors:backtraces.baseline_test', '//bazel:checked_linux_logic']
LARGE = ['//tests/config:large_code_optimized_test']


def mark(path, old, selected):
    """Only the selected actions get a fresh key on the second pass. No input or check is removed."""
    before = path.read_text()
    assert before.count(old) == 1
    env = old.removeprefix('env = ').removesuffix(',')
    new = 'env = dict(' + env + ', STEPS_TURN = ctx.var.get("steps_turn", "check")) if ' + selected + ' else (' + env + '),'
    path.write_text(before.replace(old, new))


def prepare(tree):
    mark(tree / 'bazel/rules.bzl', 'env = MALLOC_TUNING,',
         'step == "build" and ctx.label.name == "large_code_optimized"')
    mark(tree / 'bazel/proofs.bzl', 'env = dict(MALLOC_TUNING, RATTLED_PROOF_TIMES = "1") if times == "on" else MALLOC_TUNING,',
         'ctx.label.package in ["tests/language/local_items", "tests/library/errors", "tests/runner/halves"] or ctx.label.name == "checked_linux_logic"')


def digest(file):
    with file.open('rb') as handle:
        return file.stat().st_size, hashlib.file_digest(handle, 'sha256').hexdigest()


def swap():
    return {k: int(v) for k, v in (l.split() for l in Path('/proc/vmstat').read_text().splitlines())
            if k in ('pswpin', 'pswpout')}


def sample(since, samples):
    # The compiler is the only process measured here. Never log its environment or arguments.
    for comm in Path('/proc').glob('[0-9]*/comm'):
        try:
            if comm.read_text().strip() != 'rattle':
                continue
            process = comm.parent
            words = (process / 'cmdline').read_bytes().split(b'\0')
            if b'build' not in words or b'large_code_optimized' not in words:
                continue
            row = {k[:-1]: int(v[0]) for k, *v in (s.split() for s in (process / 'status').read_text().splitlines())
                   if k in ('VmRSS:', 'VmSwap:', 'VmHWM:', 'Threads:')}
            ticks = (process / 'stat').read_text().split()
            for line in (process / 'io').read_text().splitlines():
                key, value = line.split(': ')
                if key in ('rchar', 'wchar', 'read_bytes', 'write_bytes'):
                    row[key] = int(value)
            row.update(pid=process.name, seconds=round(time.monotonic()-since, 3), ticks=int(ticks[13])+int(ticks[14]),
                       major=int(ticks[11]), **swap())
            samples.append(row)
        except (OSError, IndexError, ValueError):
            pass


def run(tree, turn, label, targets):
    name = f'steps-{turn}-{label}'
    args = ['bazelisk', '--batch', 'test', *FLAGS, '--define=steps_turn='+str(turn),
            '--profile='+str(OUT / f'profile-{name}.gz'), *targets]
    samples = []
    since = time.monotonic()
    with subprocess.Popen(args, cwd=tree) as job:
        if label == 'large':
            while job.poll() is None:
                sample(since, samples)
                time.sleep(1)
            (OUT / f'proc-{name}.json').write_text(json.dumps(samples))
            if samples:
                peak = max(samples, key=lambda s: s['VmRSS'] + s['VmSwap'])
                print(name, 'peak RSS + swap KiB', peak['VmRSS'] + peak['VmSwap'], peak, flush=True)
        if job.wait():
            raise SystemExit(f'{name} failed')
    if label == 'large' and not samples:
        raise SystemExit(f'{name}: no RattleBuild samples')


def turn(n):
    arm = 'old' if n in (1, 4) else 'new'
    tree = ROOT / 'prior/rattle' if arm == 'old' else ROOT / 'rattle'
    if n in (1, 2):
        prepare(tree)
    run(tree, n, 'small', SMALL)
    run(tree, n, 'large', LARGE)
    files = tree / 'bazel-bin/tests'
    bodies = {str(f.relative_to(files)): f.stat().st_size
              for f in (files / 'config').rglob('large_code_optimized.rtb') if f.is_file()}
    (OUT / f'bodies-{n}.json').write_text(json.dumps(bodies))
    print(arm, n, 'bodies bytes', bodies, flush=True)
    outputs = {'exe': digest(files / 'config/large_code_optimized')}
    for folder in ['language/local_items', 'runner/halves', 'library/errors']:
        for kind in ['*.contracts', '*.theorem', '*.verdict']:
            for f in (files / folder).glob(kind):
                if f.is_file():
                    outputs[str(f.relative_to(files))] = digest(f)
    assert any(f.endswith('.theorem') for f in outputs)
    assert any(f.endswith('.contracts') for f in outputs)
    assert outputs['exe'][0] > 2**31
    print(arm, n, outputs, flush=True)
    (OUT / f'outputs-{n}.json').write_text(json.dumps(outputs, sort_keys=True, indent=2))


def compare():
    a, b, c, d = [json.loads((OUT / f'outputs-{n}.json').read_text()) for n in range(1, 5)]
    # The compiler's own source hash is in every proof file. Compare complete files within each build.
    assert a == d and b == c
    assert a.keys() == b.keys() and a['exe'] == b['exe']
    for f in a:
        if f.endswith('.verdict'):
            assert a[f] == b[f], f
    print('Matching executable sizes and SHA-256 digests, matching proof files on each repeat.')


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1] == 'compare':
        compare()
    else:
        turn(int(sys.argv[1]))
