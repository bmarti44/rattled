# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Trial only. One diagnostic compiler, two empty Bazel output bases, identical input trees."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

LIB = ['library/core/core', 'library/std/std']
SMALL = ['tests/language/long_tuples/sizes/sizes', 'tests/runner/halves/halves', 'tests/programs/separate/b/b']
REBUILD = LIB + SMALL
VERDICT = 'tests/language/local_items/local_items'
WHOLE = 'tests/unproved/arguments/arguments'
TREES = ['library', 'tests', 'bazel', 'logic', 'targets', 'compiler']
FACADES = {'read-header', 'read-levels', 'read-layers', 'write-levels', 'write-layers'}


def mark(tree):
    for name, expr in [('rules', 'MALLOC_TUNING'), ('proofs',
            'dict(MALLOC_TUNING, RATTLED_PROOF_TIMES = "1") if times == "on" else MALLOC_TUNING')]:
        p = tree / ('bazel/'+name+'.bzl')
        s = p.read_text()
        anchor = 'env = '+expr+','
        assert s.count(anchor)==1, anchor
        s = s.replace(anchor, 'env = dict('+expr+', STEPS_ARM = ctx.var["steps_arm"], STEPS_TURN = ctx.var["steps_turn"]),')
        # Request the actual interfaces and packed bodies too, without replacing a proof or its cache.
        if name == 'rules':
            lib = '        crate_theorem = depset([proof.theorem]),'
            binary = '    groups = {"own_proofs": files}'
            assert s.count(lib)==s.count(binary)==1
            s = s.replace(lib, lib+'\n        steps_files = depset([own.interface, own.codegen_interface], transitive = [own.bodies, own.exports]),')
            s = s.replace(binary, binary+'\n    groups["steps_files"] = depset([crate.interface, crate.codegen_interface, published], transitive = [crate.bodies, crate.exports])')
        p.write_text(s)


def inventory(root):
    # No suffix filter. Include every generated file in the package trees, including tree artifacts.
    return {str(p.relative_to(root)):p for tree in TREES for p in (root/tree).rglob('*') if p.is_file()}


def require_outputs(files):
    for base in REBUILD:
        for suffix in ['.theorem', '.contracts', '.contracts.below', '.contracts.layouts', '.contracts.records', '.typing']:
            assert base+suffix in files, base+suffix
        # Bazel puts these of a proved crate outside the library into a folder of their own.
        place = base if base in LIB else '/_unchecked/'.join(base.rsplit('/', 1))
        for suffix in ['.rti', '.rtc', '.rtb', '.rtg']:
            assert place+suffix in files, place+suffix
        for kind in ['contracts', 'theorem']:
            assert any(k.startswith(base+'.'+kind+'.cache/') for k in files), (base, kind)
    for base in [VERDICT, WHOLE]:
        for suffix in ['', '.rti', '.rtb']:
            assert base+suffix in files, base+suffix
    for path in (VERDICT+'.verdict', WHOLE+'.unproved'):
        assert path in files and files[path].stat().st_size>0, path
    assert any('.logic/' in k for k in files)


def same_bytes(a, b):
    with a.open('rb') as first, b.open('rb') as second:
        while True:
            block = first.read(1024*1024)
            if block != second.read(1024*1024):
                return False
            if not block:
                return True


def compare_files(first, current):
    if first.keys()!=current.keys():
        raise ValueError('file set changed '+str(sorted(first.keys() ^ current.keys())))
    for k in sorted(first):
        if not same_bytes(first[k], current[k]):
            raise ValueError('bytes changed '+k)


def plant(where):
    # The very same comparison runs on the real trees below. This only alters scratch data.
    with tempfile.TemporaryDirectory(dir=where) as tmp:
        name = LIB[0]+'.contracts'
        a, b = [Path(tmp)/x for x in ['a','b']]
        for root in [a,b]:
            (root/name).parent.mkdir(parents=True)
            (root/name).write_bytes(b'0 0 value Library\n')
        compare_files(inventory(a),inventory(b))
        (b/name).write_bytes(b'1 0 value Library\n')
        for fault in ['bytes changed', 'file set changed']:
            try:
                compare_files(inventory(a), inventory(b))
            except ValueError as e:
                assert str(e).startswith(fault) and name in str(e)
                print('planted change rejected', e, flush=True)
            else:
                raise AssertionError('missed '+fault)
            if fault=='bytes changed':
                (b/name).unlink()


def run(tmp, arm, n):
    tree = tmp/'work/rattle'
    if n==1:
        plant(tmp)
    subprocess.run(['sha256sum','--check',str(tmp/'diagnostic.sha256')],check=True)
    label = f'{arm}-{n}'
    out = Path('outer-results').resolve()
    out.mkdir(exist_ok=True)
    base = tmp/'small'
    assert not (base/'execroot').exists()
    cmd = ['bazelisk','--ignore_all_rc_files','--batch','--output_base='+str(base)]
    opts = ['--define=steps_arm='+arm, '--define=checked=off', '--define=proof_times=on', '--define=steps_turn='+str(n),
            '--jobs=1', '--output_groups=crate_theorem,steps_files,verdict', '--norun_validations', '--nobuild_runfile_links',
            '--//bazel:rattle=//:bootstrapped', '--//bazel:antt=//:build/antt','--@rules_rust//rust/toolchain/channel=nightly',
            '--disk_cache=', '--remote_cache=', '--remote_executor=', '--repo_contents_cache=',
            '--incompatible_strict_action_env', '--sandbox_default_allow_network=false',
            '--lockfile_mode=error', '--noshow_loading_progress', '--noshow_progress',
            '--color=no', '--curses=no', '--experimental_ui_max_stdouterr_bytes=33554432']
    targets = ['//'+':'.join(t.rsplit('/',1)) for t in REBUILD+[VERDICT, WHOLE]]
    seen = set()
    packed = False
    with subprocess.Popen([*cmd,'build',*opts,'--profile='+str(out/f'{label}.gz'),*targets],
                          cwd=tree, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as job:
        for line in job.stdout:
            sys.stdout.buffer.write(line)
            if line.startswith(b'steps-packed-v1 '):
                assert line.decode().split()==['steps-packed-v1',arm], label
                packed=True
            if line.startswith(b'steps-facade-v1 '):
                _, tag, which = line.decode().split()
                assert which==arm, (label,tag,which)
                seen.add(tag)
        assert job.wait()==0, label
    # `compare` requires all of them, so that a missing one doesn't cost the comparison of the files.
    (out/f'{label}.marks').write_text(json.dumps({'packed': packed, 'facades': sorted(seen)}))
    files = inventory(tree/'bazel-bin')
    require_outputs(files)
    prior = tmp/'first'
    if n==1:
        prior.mkdir()
        for k,file in files.items():
            (prior/k).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file,prior/k)
    compare_files(inventory(prior), files)
    data={}
    for k,file in files.items():
        with file.open('rb') as f:
            data[k]=file.stat().st_size, hashlib.file_digest(f,'sha256').hexdigest()
    (out/f'{label}.json').write_text(json.dumps(data,sort_keys=True,indent=2))
    print(label, 'directly compared', len(files),'files, bytes', sum(size for size,_ in data.values()), sorted(seen), flush=True)
    subprocess.run([*cmd,'clean','--expunge'],check=True,cwd=tree)


def timings(n):
    # Require fresh measurements in each pass. Bazel can replay stderr from cache, so
    # the action also has a different environment key each turn and no disk cache.
    rows, current = {}, None
    with gzip.open(f'times-outer-{n}.log.gz', 'rt') as f:
        for line in f:
            if line.startswith('INFO: From '):
                current = None
                if not line.startswith('INFO: From Checking the contracts of //'):
                    continue
                stem = line.split('//', 1)[1].strip().removesuffix(':').replace(':', '/')
                if stem in REBUILD:
                    assert stem not in rows, stem
                    current = rows[stem] = {'prove': 0, 'check': 0, 'decls': 0, 'command': 0}
            elif current is not None:
                words = line.split()
                if line.startswith('antt-time-v1 ') and words[2] == 'check':
                    current['check'] += int(words[4])
                    current['decls'] += int(words[5])
                elif line.startswith('rattle-time-v1 ') and words[2].startswith('probe.'):
                    current[words[2]] = int(words[3])
                elif line.startswith('rattle-time-v1 ') and words[2] == 'contracts.prove':
                    current['prove'] += int(words[3])
                if line.startswith('rattle-time-v1 ') and words[2].startswith('contracts.'):
                    current['command'] += int(words[3])
    for stem in REBUILD:
        row = rows[stem]
        assert row['prove'] >= row['check'] > 0, row
        which = {phase for phase in row if phase in ('probe.old', 'probe.new')}
        assert which == ({'probe.old'} if n == 1 else {'probe.new'}), row
        assert 'probe.headers' in row and 'probe.v_choices' in row and 'probe.owners' in row, row
        row['outside'] = row['prove'] - row['check']
    return rows


def compare():
    results = [json.loads(Path(f'outer-results/{label}.json').read_text())
               for label in ['old-1', 'new-2']]
    for label in ['old-1', 'new-2']:
        marks = json.loads(Path(f'outer-results/{label}.marks').read_text())
        assert marks == {'packed': True, 'facades': sorted(FACADES)}, (label, marks)
    times = [timings(n) for n in (1, 2)]
    for stem in REBUILD:
        rows = [arm[stem] for arm in times]
        print(stem, 'old, new, microseconds and declarations', rows)
        assert len({row['decls'] for row in rows}) == 1
    paths = set().union(*results)
    differs = [p for p in paths if not all(row.get(p) == results[0].get(p) for row in results)]
    if not paths or differs:
        raise SystemExit(f'Proof outputs differ: {sorted(differs)}')
    print(len(paths), 'complete proof outputs matched by size and SHA-256 in both passes.')


if __name__ == '__main__':
    where, what = sys.argv[1:]
    if what == 'prepare':
        mark(Path(where)/'work/rattle')
    elif what == 'compare':
        compare()
    else:
        n = int(what)
        run(Path(where), 'old' if n == 1 else 'new', n)
