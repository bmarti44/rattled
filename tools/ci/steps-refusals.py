# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Trial only. Are the compiler's refusals and messages the same with main's path and the present one, and with any number of workers?

    steps-refusals.py FOLDER

In the extracted tree of outer.py, and after its turns, the scripts of tests/prover call the compiler through a small script that
notes what it says and how it ends. They run with each path and the threads that they ask for, and with the present path and one or two
threads. Each has to pass, and what was said has to be the same each time. One crate has many faults in many functions.
"""
import shutil
import subprocess
import sys
from pathlib import Path

TESTS = ['refusals', 'lookalikes', 'unmet', 'collisions', 'hypotheses', 'threads']
TURNS = [('old', 'own'), ('new', 'own'), ('new', '1'), ('new', '2')]
FUNCTIONS = 24
NOTES = r'''
# Trial only. From here on the compiler is a script that notes what it says.
export STEPS_RATTLE=$RATTLE STEPS_WORK=$work
[[ $STEPS_RATTLE = /* ]] || STEPS_RATTLE=$PWD/$STEPS_RATTLE
RATTLE=$TEST_TMPDIR/steps-rattle
cat > "$RATTLE" <<'END'
#!/bin/bash
words=()
while (($#)); do
  if [ "$1" = --threads ] && [ "$STEPS_THREADS" != own ]; then words+=(--threads "$STEPS_THREADS"); shift 2; else words+=("$1"); shift; fi
done
status=0
"$STEPS_RATTLE" "${words[@]}" 2> "$TEST_TMPDIR/steps-now" || status=$?
grep -v '^steps-' "$TEST_TMPDIR/steps-now" > "$TEST_TMPDIR/steps-said"
cat "$TEST_TMPDIR/steps-said" >&2
{
  echo "== ${words[0]} ends with $status"
  sed "s|$STEPS_WORK|WORK|g; s|$TEST_TMPDIR|TMP|g; s|$PWD|HERE|g" "$TEST_TMPDIR/steps-said"
} >> "$TEST_UNDECLARED_OUTPUTS_DIR/said"
exit "$status"
END
chmod +x "$RATTLE"
'''
# Each second function has a bound that proofs don't support, so its bounds can't be computed. The step `theorem` has to say so of each.
# `contracts` takes such a crate, as it does in the test's own case.
FAULTS = r'''
# Trial only. Many functions with a fault, each beside one without.
{
  echo "pub trait Parse<'a, 'b> { type Out; } pub trait Sink<T> { ghost takes: { Self → ℕ }; }"
  for ((i = 0; i < FUNCTIONS; i++)); do
    echo "pub fn bad_$i<'b, P: for<'x, 'y> Parse<'x, 'y>, S: for<'a> Sink<<P as Parse<'a, 'b>>::Out>>(s: &S, b: &'b u8) requires { S-Sink.takes s.now ≡ $i } {}"
    echo "pub fn good_$i<'a, T>(x: &'a T) -> &'a T { x }"
  done
} > "$work/faults.rt"
for threads in 1 2 8; do
  own=$work/faults-$threads
  given=(--crate-name faults --proved --library-crates core --threads "$threads" "${logic[@]}" --checked-logic "$CHECKED_LOGIC" "${below[@]}")
  "$RATTLE" contracts "${given[@]}" --output "$own.contracts" "$work/faults.rt"
  cmp "$work/faults-1.contracts" "$own.contracts"
  if "$RATTLE" theorem "${given[@]}" --contracts "$own.contracts" --output "$own.theorem" "$work/faults.rt" 2> "$own.errors"; then
    echo "the crate with faults was accepted"
    exit 1
  fi
  if grep "compiler bug" "$own.errors"; then exit 1; fi
  diff "$work/faults-1.errors" "$own.errors"
  said=$(grep -c 'only if its own' "$own.errors") || true
  [ "$said" = FUNCTIONS ] || { echo "$said of FUNCTIONS faults are said:"; cat "$own.errors"; exit 1; }
done
'''.replace('FUNCTIONS', str(FUNCTIONS))


def patch(tree):
    for name, text in [('steps', NOTES), ('lookalikes', FAULTS)]:
        with (tree / f'tests/prover/{name}.sh').open('a', encoding='utf-8') as file:
            file.write(text)
    # This one doesn't read steps.sh, and sets up its folder itself.
    path = tree / 'tests/prover/hypotheses.sh'
    before, folder, after = path.read_text().partition('mkdir -p "$work"\n')
    assert folder and 'steps.sh' not in before + after
    path.write_text(before + folder + NOTES + after)


def require_equal(first, now):
    """By test and shard, all that the compiler said."""
    if not first or first.keys() != now.keys():
        raise ValueError(f'other tests: {sorted(first.keys() ^ now.keys())}')
    for key in sorted(first):
        if first[key] != now[key]:
            before, after = first[key].splitlines(), now[key].splitlines()
            at = next((i for i, pair in enumerate(zip(before, after)) if pair[0] != pair[1]), min(len(before), len(after)))
            raise ValueError(f'other words in {key}, line {at + 1}: {before[at:at + 1]} and {after[at:at + 1]}')


def planted(said):
    key = max(said, key=lambda name: said[name].count(b'ends with 1'))
    for fault, spoiled in [('other words', {**said, key: said[key].replace(b'ends with 1', b'ends with 0', 1)}),
                           ('other tests', {name: text for name, text in said.items() if name != key})]:
        try:
            require_equal(said, spoiled)
        except ValueError as error:
            assert str(error).startswith(fault), error
            print('planted change rejected:', error)
        else:
            raise AssertionError('missed ' + fault)


def main(root):
    tree, base, out = root / 'work/rattle', root / 'refusals', Path('outer-results/refusals').resolve()
    patch(tree)
    bazel = ['bazelisk', '--batch', f'--output_base={base}']
    options = ['--define=checked=off', '--define=steps_arm=new', '--define=steps_turn=0', '--noshow_progress', '--symlink_prefix=bazel-',
               '--disk_cache=', '--remote_cache=', '--remote_executor=', '--nocache_test_results', '--nozip_undeclared_test_outputs',
               '--test_output=errors', '--keep_going', '--//bazel:rattle=//:bootstrapped', '--//bazel:antt=//:build/antt']
    first, failed = None, []
    for arm, threads in TURNS:
        ended = subprocess.run([*bazel, 'test', *options, f'--test_env=STEPS_ARM={arm}', f'--test_env=STEPS_THREADS={threads}',
                                *[f'//tests/prover:{name}_test' for name in TESTS]], cwd=tree).returncode
        if ended:
            failed.append(f'{arm}, {threads}: Bazel ended with {ended}')
        logs, said = (tree / 'bazel-testlogs/tests/prover').resolve(), {}
        for file in logs.rglob('said'):
            said[str(file.relative_to(logs))] = file.read_bytes()
        keep = out / f'{arm}-{threads}'
        for name, text in said.items():
            (keep / name).parent.mkdir(parents=True, exist_ok=True)
            (keep / name).write_bytes(text)
        refusals = sum(text.count(b'ends with 1') for text in said.values())
        print(f'{arm}, threads {threads}: {len(said)} tests and shards, {refusals} refusals, {sum(map(len, said.values()))} bytes', flush=True)
        if first is None:
            first = said
            assert len({name.split('/')[0] for name in said}) == len(TESTS) and refusals > 50, sorted(said)
            planted(said)
        else:
            try:
                require_equal(first, said)
            except ValueError as error:
                failed.append(f'{arm}, {threads}: {error}')
    subprocess.run([*bazel, 'clean', '--expunge'], cwd=tree, check=True)
    shutil.rmtree(base, ignore_errors=True)
    if failed:
        sys.exit('\n'.join(failed))
    print('The same words and the same ends each time')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
