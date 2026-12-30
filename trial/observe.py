#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Sample the four ordinary theorem processes on Linux. Raw ticks are a lower bound."""
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def observe(proc, stems, records):
    for folder in proc.glob('[0-9]*'):
        try:
            if folder.stat().st_uid != os.getuid() or (folder / 'comm').read_bytes().strip() != b'rattle':
                continue
            args = (folder / 'cmdline').read_bytes().decode(errors='replace').split('\0')
            if len(args) < 3 or Path(args[0]).name != 'rattle' or args[1] != 'theorem':
                continue
            output = args[args.index('--output') + 1]
            label = stems.get(output.partition('/bin/')[2])
            if not label or args[args.index('--crate-name') + 1] != label.split(':')[1]:
                continue
            # A sandbox can give this process another PID. Save both ends of NSpid.
            status = (folder / 'status').read_text(errors='replace')
            fields = (folder / 'stat').read_text().rsplit(') ', 1)[1].split()
            key = f'{folder.name}.{fields[19]}'
            pids = re.search(r'(?m)^NSpid:\s+([\d \t]+)$', status)
            ids = list(map(int, pids[1].split())) if pids else [int(folder.name)]
            row = records.setdefault(key, dict(label=label, output=output, pids=ids, samples=0, hwm_kib=0, swap_kib=0))
            row['samples'] += 1
            row['user_ticks'], row['system_ticks'] = int(fields[11]), int(fields[12])
            for source, name in [('VmHWM', 'hwm_kib'), ('VmSwap', 'swap_kib')]:
                value = re.search(r'(?m)^' + source + r':\s+(\d+) kB$', status)
                if value:
                    row[name] = max(row[name], int(value[1]))
        except (OSError, ValueError, IndexError):
            continue  # process left while it was being read


def main(destination, command):
    targets = (destination.parents[1] / 'targets').read_text().splitlines()
    stems = {label[2:].replace(':', '/') + '.theorem': label for label in targets}
    report = dict(hz=os.sysconf('SC_CLK_TCK'), interval_s=1, processes={})
    start = time.process_time()
    child = subprocess.Popen(command)
    while True:
        try:
            status = child.wait(timeout=report['interval_s'])
            break
        except subprocess.TimeoutExpired:
            observe(Path('/proc'), stems, report['processes'])
    report['observer_cpu_s'] = time.process_time() - start
    destination.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    # Input format for the stock tools/ci/theorem_times.py reporter.
    steps = {row['output']: (row['user_ticks'] + row['system_ticks']) / report['hz']
             for row in report['processes'].values()}
    with gzip.open(destination.with_name('proofs-sampled.json.gz'), 'wt') as stream:
        json.dump({'steps': steps}, stream)
    return status if status >= 0 else 128 - status


if __name__ == '__main__':
    sys.exit(main(Path(sys.argv[1]), sys.argv[2:]))
