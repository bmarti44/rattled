# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Trial only. The large programs of tests/config with main's compiler and with steps-2's, each from nothing, on one machine.

    steps-large.py FOLDER TURN     one turn of TURNS
    steps-large.py FOLDER report   the table of all turns. It fails if one is missing, or if a file differs

Every second it looks at each step of the compiler that makes one of these programs, and at the whole machine. So a peak of less than
a second can be missed.
"""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

TURNS = [('main', 4), ('steps2', 4), ('steps2', 4), ('main', 4), ('steps2', 2)]
PROGRAMS = ['large_code', 'large_code_optimized', 'large_data', 'large_data_optimized']
TREE_MODEL = ['tree_model.o3', 'tree_model.o3_crates']  # with one thread, as their targets say
OUT = Path('large-results').resolve()
TICKS = os.sysconf('SC_CLK_TCK')
PAGE = os.sysconf('SC_PAGE_SIZE')
GIB = 2**30
PROC = Path('/proc')


def machine():
    """What the whole machine has counted: seconds that a processor was idle and waited for the disk, seconds that some or all tasks
    were held up for the disk or for memory, and bytes that went to and came from swap."""
    now = {'wait': int((PROC / 'stat').read_text().split('\n', 1)[0].split()[5]) / TICKS}
    for kind in ('io', 'memory'):
        for line in (PROC / 'pressure' / kind).read_text().splitlines():
            who, *_, total = line.split()
            now[f'{kind}_{who}'] = int(total.partition('=')[2]) / 1e6
    for line in (PROC / 'vmstat').read_text().splitlines():
        key, value = line.split()
        if key in ('pswpin', 'pswpout'):
            now[key] = int(value) * PAGE
    info = {key: int(value.split()[0]) * 1024 for key, value in
            (line.split(':') for line in (PROC / 'meminfo').read_text().splitlines())}
    return {**now, 'swap_used': info['SwapTotal'] - info['SwapFree'], 'used': info['MemTotal'] - info['MemAvailable']}


def steps():
    """Each step of the compiler that makes one of the programs, by what it is and what it writes. Never its environment."""
    found = {}
    for comm in PROC.glob('[0-9]*/comm'):
        try:
            if comm.read_text().strip() != 'rattle':
                continue
            process = comm.parent
            words = (process / 'cmdline').read_bytes().decode().split('\0')
            if '--crate-name' not in words or '--output' not in words:
                continue
            if words[words.index('--crate-name') + 1] not in PROGRAMS:
                continue
            status = {key: value.split() for key, value in
                      (line.split(':', 1) for line in (process / 'status').read_text().splitlines())}
            fields = (process / 'stat').read_text().rpartition(')')[2].split()
            count = dict(line.split(': ') for line in (process / 'io').read_text().splitlines())
            threads = int(words[words.index('--threads') + 1]) if '--threads' in words else 0
            resident, swapped = (int(status.get(key, ['0'])[0]) * 1024 for key in ('VmRSS', 'VmSwap'))
            name = f"{words[1]} {Path(words[words.index('--output') + 1]).name}"
            found[f'{process.name} {fields[19]}'] = {
                'step': name, 'threads': threads, 'rss': resident, 'swap': swapped, 'processor': (int(fields[11]) + int(fields[12])) / TICKS,
                'faults': int(fields[9]), 'read': int(count['read_bytes']), 'written': int(count['write_bytes'])}
        except (OSError, IndexError, ValueError, KeyError):
            pass  # it ended meanwhile
    return found


class Watch:
    """Keeps one row for each process, with its last counts and its peaks, and what the machine counted while it ran."""

    def __init__(self):
        self.rows, self.peak, self.stop = {}, {'swap_used': 0, 'used': 0}, threading.Event()
        self.thread = threading.Thread(target=self.run)

    def run(self):
        while not self.stop.wait(1):
            self.look(time.monotonic(), machine(), steps())

    def look(self, now, whole, found):
        for key in self.peak:
            self.peak[key] = max(self.peak[key], whole[key])
        for key, it in found.items():
            row = self.rows.setdefault(key, {'step': it['step'], 'threads': it['threads'], 'began': now, 'first': whole,
                                             'peak': 0, 'peak_swap': 0, 'peak_rss': 0})
            row.update(ended=now, last=whole, processor=it['processor'], faults=it['faults'], read=it['read'], written=it['written'],
                       peak=max(row['peak'], it['rss'] + it['swap']), peak_swap=max(row['peak_swap'], it['swap']),
                       peak_rss=max(row['peak_rss'], it['rss']))


def digests(folder, name):
    """The size and SHA-256 of every file of this target."""
    found = {}
    for file in folder.glob(name + '*'):
        if file.is_file() and (file.name == name or file.name.startswith(name + '.')):
            with file.open('rb') as stream:
                found[file.name] = [file.stat().st_size, hashlib.file_digest(stream, 'sha256').hexdigest()]
    return found


def require_equal(first, now):
    """Each target of this turn has to have the same files as in the first one, with the same bytes."""
    if not now or (strange := now.keys() - first.keys()):
        raise ValueError(f'other targets: {sorted(strange) if now else "none"}')
    for name in sorted(now):
        if missing := first[name].keys() ^ now[name].keys():
            raise ValueError(f'other files: {sorted(missing)}')
        if differ := sorted(key for key in now[name] if first[name][key] != now[name][key]):
            raise ValueError(f'other bytes: {differ}')


def run(root, n):
    arm, threads = TURNS[n - 1]
    tree = root / 'test/rattle'
    subprocess.run(['sha256sum', '--check', '--quiet', OUT / 'compilers.sha256'], check=True, cwd=root)
    subprocess.run(['install', '-m', '700', root / arm, tree / 'build/rattle'], check=True)
    # Only in the extracted copy, and only for the last turn. All others use the targets as they are.
    spec = tree / 'tests/config/BUILD.bazel'
    needle = 'threads = 4 if name == "large_code" else 1'
    text = spec.read_text()
    assert text.count(needle) == 1
    if threads != 4:
        spec.write_text(text.replace(needle, needle.replace('= 4', f'= {threads}')))
    key = f'{n}-{arm}-{threads}'
    base = root / f'base-{key}'
    assert not base.exists()
    bazel = ['bazelisk', '--batch', f'--output_base={base}']
    # Jobs and memory as in a part of a full run, which are Bazel's own. So it runs no two of the largest steps at once.
    options = ['--define=checked=off', '--symlink_prefix=bazel-', '--noshow_progress', '--nocache_test_results', '--disk_cache=',
               '--remote_cache=', '--remote_executor=', '--test_output=errors', '--//bazel:rattle=//:bootstrapped',
               '--//bazel:antt=//:build/antt']
    if threads == 4:
        found = subprocess.run([*bazel, 'query', '--noshow_progress', 'filter("config:large_(code|data)", tests(//tests/config:all))'],
                               cwd=tree, check=True, stdout=subprocess.PIPE, text=True).stdout.split()
        assert {f'//tests/config:{name}_test' for name in PROGRAMS} <= set(found), found
    else:
        found = ['//tests/config:large_code_optimized_test']
    print(key, *sorted(found), flush=True)
    watch, before, began = Watch(), machine(), time.monotonic()
    watch.thread.start()
    try:
        subprocess.run([*bazel, 'test', *options, f'--profile={OUT}/profile-{key}.gz', *sorted(found)], cwd=tree, check=True)
    finally:
        watch.stop.set()
        watch.thread.join()
        whole = {'seconds': time.monotonic() - began, 'first': before, 'last': machine(), **watch.peak}
        result = {'arm': arm, 'threads': threads, 'whole': whole, 'steps': sorted(watch.rows.values(), key=lambda row: row['began'])}
        (OUT / f'large-{key}.json').write_text(json.dumps(result))
    if threads == 4 and n <= 2:
        subprocess.run([*bazel, 'test', *options, *[f'//tests/dialect/tree_model:{name}_test' for name in TREE_MODEL]], cwd=tree, check=True)
    files = {}
    for name in PROGRAMS if threads == 4 else ['large_code_optimized']:
        files[name] = digests(tree / 'bazel-bin/tests/config', name)
        assert name in files[name], sorted(files[name])
    if threads == 4 and n <= 2:
        for name in TREE_MODEL:
            files[name] = digests(tree / 'bazel-bin/tests/dialect/tree_model', name)
            assert name in files[name], sorted(files[name])
    (OUT / f'files-{key}.json').write_text(json.dumps(files, indent=1, sort_keys=True))
    made = [size for found in files.values() for size, _ in found.values()]
    print(f'{key}: {len(made)} files, {sum(made)} bytes', flush=True)
    subprocess.run([*bazel, 'clean', '--expunge'], check=True, cwd=tree)


def cells(row):
    """Minutes, processor minutes, the machine's minutes of waiting for the disk, and GiB."""
    gone = {key: row['last'][key] - row['first'][key] for key in row['first']}
    return [f"{value:.2f}" for value in (
        row['seconds'] / 60, row['processor'] / 60, gone['wait'] / 60, gone['io_some'] / 60, gone['memory_full'] / 60, row['peak'] / GIB,
        row['peak_swap'] / GIB, gone['pswpout'] / GIB, gone['pswpin'] / GIB)] + [str(row['faults'])]


def report():
    lines = ['Minutes and GiB. The waits and the swapped bytes are the whole machine\'s while the step ran.', '',
             '| Turn | Step | clock | processor | waiting for the disk | disk held up some | memory held up all | peak RSS and swap '
             '| most in swap | swapped out | swapped in | major faults |', '|---|---|' + '---:|' * 10]
    wrong, files = [], {}
    for n, (arm, threads) in enumerate(TURNS, 1):
        key = f'{n}-{arm}-{threads}'
        try:
            it = json.loads((OUT / f'large-{key}.json').read_text())
            files[key] = json.loads((OUT / f'files-{key}.json').read_text())
        except FileNotFoundError:
            wrong.append(f'{key} has no result')
            continue
        whole = it['whole']
        lines.append(f"| {key} | **all, with std** | {whole['seconds'] / 60:.2f} | | {(whole['last']['wait'] - whole['first']['wait']) / 60:.2f} "
                     f"| | | {whole['used'] / GIB:.2f} in RAM | {whole['swap_used'] / GIB:.2f} | | | |")
        for row in it['steps']:
            row['seconds'] = row['ended'] - row['began']
            if row['seconds'] >= 20:
                lines.append(f"| {key} | {row['step']}, {row['threads']} threads | " + ' | '.join(cells(row)) + ' |')
        if not any(row['step'].startswith('build ') and row['threads'] == threads for row in it['steps']):
            wrong.append(f'{key} has no step that builds with {threads} threads')
    first = next(iter(files.values()), {})
    for key, found in files.items():
        try:
            require_equal(first, found)
            lines.append(f'\n{key}: all {sum(map(len, found.values()))} files have the same bytes as in the first turn')
        except ValueError as error:
            wrong.append(f'{key}: {error}')
    route = (OUT / 'route').read_text().strip()
    if route != 'same':
        wrong.append("steps-2's compiler, made here in the same way as main's, isn't the one of get-compiler")
    text = '\n'.join(lines + [''] + [f'WRONG: {it}' for it in wrong])
    print(text)
    (OUT / 'report.md').write_text(text + '\n')
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(summary, 'a', encoding='utf-8') as file:
            file.write(text + '\n')
    if wrong:
        sys.exit(1)


if __name__ == '__main__':
    where, what = sys.argv[1:]
    if what == 'report':
        report()
    else:
        run(Path(where), int(what))
