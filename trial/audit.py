#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Require fresh proof actions, matching outputs and refusal controls on a single worker."""
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

TARGETS = ('//compiler/backend/codegen/optimizing/passes/simplify:simplify',
           '//compiler/proving/proof-terms:proof_terms', '//compiler/resolve:resolve', '//compiler/types:types')
LOGIC = ('//bazel:checked_logic', '//bazel:checked_linux_logic', '//compiler:front_logic')
EXPECTED = {'heap', 'base', 'proof_terms', 'types', 'statements'}
TESTS = {'//tests/prover:cutoff_test', '//tests/prover/axioms:refusals_test'}
SUFFIXES = ('.contracts', '.contracts.layouts', '.contracts.below', '.contracts.records',
            '.theorem', '.typing', '.tests.theorem')
STEMS = [label[2:].replace(':', '/') for label in TARGETS]
REQUIRED = sorted(stem + suffix for stem in STEMS for suffix in SUFFIXES)
PHASES = 'load resolve check mir typed assemble files read merge inputs prove finish'.split()
HASH = re.compile(r'[a-f0-9]{64}')


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def one(items, reason):
    items = list(items)
    need(len(items) == 1, (reason, len(items)))
    return items[0]


def read(path):
    return json.loads(path.read_bytes())


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + '\n')


def identity(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(sha256=digest, bytes=path.stat().st_size)


def files(root):
    found = {}
    extensions = SUFFIXES + ('.oantt', '.rti', '.rtc', '.hashes', '.linked-theorem')
    for group in ('compiler', 'library', 'bazel'):
        for path in (root / group).rglob('*'):
            relative = path.relative_to(root)
            if (path.name.endswith(extensions) or any(part.endswith(('.cache', '_logic')) for part in relative.parts)):
                if path.is_file():
                    need(not path.is_symlink(), ('linked proof artifact', relative))
                    found[str(relative)] = identity(path)
    return found


def validate(found):
    for name in REQUIRED:
        need(name in found, ('missing proof artifact', name))
        if name.endswith(('.theorem', '.typing', '.contracts')):
            need((found[name]['bytes'] == 0) == name.endswith('.tests.theorem'), ('unexpected empty marker', name))
    for stem in STEMS:
        need(any(k.startswith(stem + '.theorem.cache/') and k.endswith('.oantt') for k in found),
             ('missing checked theorem modules', stem))
    for name, row in found.items():
        need(HASH.fullmatch(row['sha256']) and row['bytes'] >= 0, ('bad file record', name))


def first_byte(a, b):
    offset = 0
    with a.open('rb') as left, b.open('rb') as right:
        while True:
            x, y = left.read(2**20), right.read(2**20)
            if x != y:
                index = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
                return dict(offset=offset + index, A_hex=x[index:index+1].hex() or 'EOF',
                            B_hex=y[index:index+1].hex() or 'EOF')
            if not x:
                return None
            offset += len(x)


def delta(a, b):
    return {key: dict(A=a.get(key), B=b.get(key)) for key in sorted(a.keys() | b.keys()) if a.get(key) != b.get(key)}


def record(folder, output, retained):
    root = output.resolve()
    found = files(root)
    write(folder / 'proofs.json', found)
    reference = read(folder.parent / 'reference.json')
    selected = {name: found[name] for name in REQUIRED if name in found}
    write(folder / 'vs398.json', delta(reference['proofs'], selected))
    if folder.name == 'A':
        validate(found)
        retained.mkdir()
        for name in REQUIRED:
            path = retained / name
            path.parent.mkdir(parents=True, exist_ok=True)
            os.link(root / name, path)
    else:
        need(folder.name == 'B', 'unknown arm')
        previous = read(folder.parent / 'A/proofs.json')
        report = dict(manifest=delta(previous, found), byte_compared=[], first_differences={})
        for name in REQUIRED:
            if name not in found:
                continue
            diff = first_byte(retained / name, root / name)
            report['byte_compared'].append(name)
            if diff:
                report['first_differences'][name] = diff
        write(folder.parent / 'delta.json', report)
        # Preserve both controls and both timing reports even if outputs differ.
        if report['manifest'] or report['first_differences']:
            print('Output mismatch recorded in delta.json. The final comparison will reject it.', file=sys.stderr)


def verify_files(base):
    a, b = [read(base / tag / 'proofs.json') for tag in ('A', 'B')]
    report = read(base / 'delta.json')
    changes = delta(a, b)
    need(report['manifest'] == changes, 'inconsistent delta')
    need(not changes and not report['first_differences'] and report['byte_compared'] == REQUIRED,
         ('different or unverified bytes', len(changes), list(changes)[:8]))
    validate(a)
    validate(b)
    return len(a)


def fresh(events, kind, label):
    title = f'Checking the {kind} of {label}'
    action = one((e for e in events if e.get('name') == title and e.get('cat') == 'action processing'
                  and e.get('args', {}).get('mnemonic') == 'Rattle' + kind.title()), title)
    run = one((e for e in events if e.get('name') == 'subprocess.run' and e.get('ph') == 'X'
               and e.get('cat') == 'general information'
               and e['pid'] == action['pid'] and e['tid'] == action['tid']
               and action['ts'] <= e['ts'] < e['ts'] + e['dur'] <= action['ts'] + action['dur']),
              'fresh subprocess for ' + title)
    return dict(start_us=run['ts'], subprocess_us=run['dur'], action_us=action['dur'])


def spans(events):
    targets = {}
    for label in TARGETS:
        runs = {kind: fresh(events, kind, label) for kind in ('contracts', 'theorem', 'typing')}
        runs['tests.theorem'] = fresh(events, 'theorem', label + '.tests')
        targets[label] = runs
    return dict(targets=targets, logic={label: fresh(events, 'logic', label) for label in LOGIC})


def block(log, label):
    title = 'Checking the theorem of ' + label + ':\n'
    return one((s for s in re.split(r'(?m)^INFO: From ', log) if s.startswith(title)), title)


def theorem(log, label, limit):
    data = block(log, label)
    pid, workers, check, decls, reused, elapsed, admission = map(int, one(
        re.findall(r'(?m)^antt-time-v1 (\d+) check (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$', data), label))
    crate = label.split(':')[1]
    phases = re.findall(rf'(?m)^rattle-time-v1 {crate} theorem\.(\w+) (\d+)$', data)
    need([name for name, value in phases] == PHASES, ('unexpected theorem phases', label, phases))
    values = {name: int(value) for name, value in phases}
    prove = values['prove']
    need(workers == 4 and decls > 0 and reused == 0, ('unexpected workers or declaration reuse', label))
    need(set(re.findall(r'(?m)^antt-time-v1 (\d+) ', data)) == {str(pid)}, 'mixed checker processes')
    need(0 < check <= prove and sum(values.values()) <= limit and min(elapsed, admission) > 0,
         ('invalid intervals', label, check, prove, sum(values.values()), limit))
    return dict(pid=pid, workers=workers, declarations=decls, reused=reused, phases_us=values,
                prove_us=prove, check_us=check, generation_and_setup_us=prove - check,
                outside_prove_us=limit - prove, elab_worker_us=elapsed, admission_worker_us=admission)


def tests_marker(log, label, limit):
    data = block(log, label + '.tests')
    crate = label.split(':')[1]
    micros = int(one(re.findall(rf'(?m)^rattle-time-v1 {crate} theorem\.tests (\d+)$', data), label + '.tests'))
    need(0 <= micros <= limit and 'antt-time-v1 ' not in data, ('unexpected test marker', label))
    return micros


def sample(raw, label, pid):
    matches = [row for row in raw['processes'].values() if row['label'] == label]
    if not matches:
        return None
    row = one(matches, ('repeated theorem process', label))
    need(pid in row['pids'] and raw['hz'] > 0 and row['samples'] > 0, ('unmatched process', label))
    return dict(samples=row['samples'], cpu_lower_s=(row['user_ticks'] + row['system_ticks']) / raw['hz'],
                hwm_kib=row['hwm_kib'], swap_kib=row['swap_kib'])


def controls(events):
    done, seen = set(), set()
    for event in events:
        for kind, names in [('testSummary', done), ('testResult', seen)]:
            if kind not in event:
                continue
            test = event['id'][kind]['label']
            row = event[kind]
            passed = row.get('overallStatus' if kind == 'testSummary' else 'status') == 'PASSED'
            need(test not in names and passed and not row.get('cachedLocally')
                 and not row.get('executionInfo', {}).get('cachedRemotely')
                 and int(row.get('totalNumCached', 0)) == 0, ('missing, cached or failed control', test))
            names.add(test)
    need(done == seen == TESTS, 'incomplete controls')
    return sorted(done)


def usage(file):
    wall, user, system, rss, status = file.read_text().strip().split(',')
    seconds, cpu, peak = float(wall), float(user) + float(system), int(rss)
    need(status == '0' and math.isfinite(cpu) and math.isfinite(seconds) and
         min(seconds, cpu) >= 0 and peak > 0, ('failed process', file))
    return dict(wall_s=seconds, cpu_s=round(cpu, 2), maxrss_kib=peak)


def timing(folder):
    start, built, end = map(float, (folder / 'seconds').read_text().split())
    need(start < built < end, 'invalid object and link times')
    units = {n: usage(folder / (n + '.time')) for n in EXPECTED | {'link'}}
    return dict(wall_s=end-start, object_wall_s=built-start, link_wall_s=end-built,
                bytes=int((folder / 'bytes').read_text()), cpu_s=sum(x['cpu_s'] for x in units.values()),
                parts=units)


def verify_objects(base):
    def manifest(path):
        lines = path.read_text().splitlines()
        result = {}
        for line in lines:
            digest, name = line.split()
            need(name not in result and re.fullmatch(r'[a-f0-9]{64}', digest), 'invalid manifest')
            result[name] = digest
        return result
    a, b, c = [manifest(base / tag / 'objects.sha256') for tag in ('A', 'B', 'repeat')]
    need(a.keys() == b.keys() and len(a) > len(EXPECTED) and b == c, 'missing or unstable objects')
    need({n for n in a if a[n] != b[n]} == {f'./{n}.object' for n in EXPECTED}, 'wrong object selection')
    for file in ('compiler.sha256', 'bodies.sha256'):
        a, b, c = [(base / tag / file).read_bytes() for tag in ('A', 'B', 'repeat')]
        need(b == c and (a == b) == (file == 'bodies.sha256'), ('bad stage inputs or repeats', file))


def host_stats(folder):
    pressure = (folder / 'pressure').read_text()
    changes = {}
    for kind in ('pswpin', 'pswpout', 'oom_kill'):
        before, after = map(int, re.findall(rf'(?m)^{kind} (\d+)$', pressure))
        need(after >= before and (kind != 'oom_kill' or after == before), 'invalid or disturbed host')
        changes[kind] = after - before
    host = read(folder / 'host.json')
    controls_host = read(folder / 'control.json')
    for stats in (host, controls_host):
        need(stats['exit_status'] == 0 and stats['processors'] == 4 and stats['memory_gib'] > 0,
             'wrong runner or failed process')
    return dict(changes=changes, memory_gib=host['memory_gib'], disk_gib=host['disk_gib'],
                waited_percent=host['waited_percent'], controls_memory_gib=controls_host['memory_gib'])


def arm(folder):
    with gzip.open(folder / 'profile.gz') as stream:
        actions = spans(json.load(stream)['traceEvents'])
    log = (folder / 'build.log').read_text(errors='replace')
    cpu = read(folder / 'cpu.json')
    results = {}
    for label, runs in actions['targets'].items():
        limit = runs['theorem']['subprocess_us']
        info = theorem(log, label, limit)
        results[label] = dict(info, subprocess_us=limit, sampled=sample(cpu, label, info['pid']),
                              test_marker_us=tests_marker(log, label, runs['tests.theorem']['subprocess_us']))
    with (folder / 'events').open() as stream:
        passed = controls(map(json.loads, stream))
    return dict(compiler=(folder / 'compiler.sha256').read_text().split()[0], setup=timing(folder),
                build=usage(folder / 'build.time'), tests=usage(folder / 'tests.time'),
                host=host_stats(folder), actions=actions, theorem=results, controls=passed,
                observer_cpu_s=cpu['observer_cpu_s'], changed_reference_files=len(read(folder / 'vs398.json')))


def union_us(runs):
    end = total = 0
    for row in sorted(runs, key=lambda r: r['start_us']):
        left = row['start_us']
        right = left + row['subprocess_us']
        total += max(0, right - max(end, left))
        end = max(end, right)
    return total


def savings(a, b):
    rows = {}
    for label in TARGETS:
        x, y = a['theorem'][label], b['theorem'][label]
        need(x['declarations'] == y['declarations'], ('different declarations', label))
        saved = {key[:-3] + '_s': (x[key] - y[key]) / 1e6 for key in (
            'subprocess_us', 'prove_us', 'generation_and_setup_us', 'check_us', 'outside_prove_us',
            'elab_worker_us', 'admission_worker_us')}
        if x['sampled'] and y['sampled']:
            for key in ('cpu_lower_s', 'hwm_kib', 'swap_kib'):
                saved['sampled_cpu_delta_s' if key == 'cpu_lower_s' else 'sampled_' + key] = x['sampled'][key] - y['sampled'][key]
        rows[label] = saved
    totals = {}
    for name, labels in [('top_three', TARGETS[:3]), ('with_types', TARGETS)]:
        totals[name] = {key: sum(rows[label][key] for label in labels)
                        for key in ('subprocess_s', 'generation_and_setup_s', 'check_s', 'outside_prove_s')}
        if all('sampled_cpu_delta_s' in rows[label] for label in labels):
            totals[name]['sampled_cpu_delta_s'] = sum(rows[label]['sampled_cpu_delta_s'] for label in labels)
        values = [union_us(run['actions']['targets'][label]['theorem'] for label in labels) for run in (a, b)]
        totals[name]['union_s'] = (values[0] - values[1]) / 1e6
    return dict(by_label=rows, totals=totals,
                build_s=a['build']['wall_s'] - b['build']['wall_s'],
                build_cpu_s=a['build']['cpu_s'] - b['build']['cpu_s'],
                maxrss_kib=a['build']['maxrss_kib'] - b['build']['maxrss_kib'],
                host_gib=a['host']['memory_gib'] - b['host']['memory_gib'])


def compare(base):
    verify_objects(base)
    need((base / 'targets').read_text().splitlines() == list(TARGETS), 'wrong requested labels')
    a, b = [arm(base / tag) for tag in ('A', 'B')]
    again = timing(base / 'repeat')
    extra = [v['wall_s'] - a['setup']['wall_s'] for v in [b['setup'], again]]
    saved = savings(a, b)
    flags = ['A first. Whole build and setup differences are exploratory.']
    for tag, info in [('A', a), ('B', b)]:
        if any(info['host']['changes'].values()) or info['host']['waited_percent'].get('memory_full', 0):
            flags.append(tag + ' paging or memory pressure')
        if any(not row['sampled'] for row in info['theorem'].values()):
            flags.append(tag + ' incomplete CPU sampling')
        if info['changed_reference_files']:
            flags.append(tag + ' differs from the historical R398 fixture')
    if saved['host_gib'] < 0 or saved['maxrss_kib'] < 0:
        flags.append('higher measured peak memory in B')
    return dict(A=a, B=b, repeat=again, saved=saved, review=flags,
                acquire=usage(base / 'acquire/acquire.time'),
                image_mode=(base / 'acquire/image-mode').read_text().strip(),
                extra_subset_s=extra, build_less_extra_s=[saved['build_s'] - cost for cost in extra],
                extra_subset_cpu_s=[v['cpu_s'] - a['setup']['cpu_s'] for v in [b['setup'], again]],
                equal_files=verify_files(base))


if __name__ == '__main__':
    op, path, *args = sys.argv[1:]
    if op == 'files':
        record(Path(path), *map(Path, args))
    elif op == 'stages':
        verify_objects(Path(path))
    else:
        result = {'arm': arm, 'compare': compare}[op](Path(path))
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
