#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
tools/ci/use-antt
cd rattle
file=tests/dialect/late_casts/src/main.rs
cp "$file" ../assertions.rs
cat > "$file" <<'EOF'
// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

trait Depth {
    fn depth() -> u8;
}

impl Depth for &u8 {
    fn depth() -> u8 { 1 }
}
impl Depth for &&u8 {
    fn depth() -> u8 { 2 }
}
impl Depth for &&&u8 {
    fn depth() -> u8 { 3 }
}

fn seen<T: Depth>(value: T) -> T {
    println!("{}", T::depth());
    value
}
fn plain<T>(value: T) -> T { value }

fn main() {
    let _: &u8 = seen(&&&1u8 as &_) as &_;
    let _: &u8 = seen(&&1u8 as &_) as &_;
    let _: &u8 = seen(&&&1u8 as &_) as &u8;
    let _: &u8 = seen(&&&1u8 as &_) as _;
    let _: &u8 = seen(&&&1u8 as &_);
    let _: &u8 = seen(&&&1u8) as &_;
    let _: &u8 = seen(plain(&&&1u8 as &_)) as &_;
    let _: &u8 = seen(&&&1u8 as &u8) as &_;
    let _: &u8 = seen(plain(&&&1u8) as &_) as &_;
    let _: &u8 = plain(seen(&&&1u8 as &_) as &_);
    let _: &&u8 = (&seen(&&&1u8 as &_)) as &&u8;
    let _: &&&u8 = (&&seen(&&&1u8 as &_)) as &&&u8;
    let _: &[u8] = plain(&[1u8, 2] as &_) as &[u8];
}

EOF
bazelisk build --noshow_progress --norun_validations //tests/dialect/late_casts:late_casts
bazel-bin/tests/dialect/late_casts/late_casts | tee ../actual
paste -sd, ../actual
printf '%d\n' 3 2 3 3 1 3 3 1 3 3 3 3 > ../rust100
cmp ../rust100 ../actual || diff -u ../rust100 ../actual || echo 'Found a different answer'
mv ../assertions.rs "$file"
errors=0
bazelisk test --noshow_progress --norun_validations --test_output=errors //tests/dialect/late_casts:all //tests/dialect/hinted_comparisons:all || errors=1
export RUSTUP_TOOLCHAIN=1.100.0
rustup toolchain install --profile minimal "$RUSTUP_TOOLCHAIN"
bazelisk test --noshow_progress --norun_validations //tests/random/sample:app_interpreter_test
bazelisk build --noshow_progress --norun_validations --output_groups=code //library/{core,os,access,heap,global,alloc,std}
bazelisk build --noshow_progress --norun_validations //tests/random:random_program
mkdir "$RUNNER_TEMP/tools"
cp -RL build/rattle bazel-bin/tests/random/random_program bazel-bin/library "$RUNNER_TEMP/tools"
cd ..
tools/ci/random_tests.py one "$RUNNER_TEMP/tools" 1421001 inference || errors=1
cmp rust100 actual || errors=1
(cd rattle && bazelisk build --noshow_progress --output_groups=own_proofs //compiler/typeck:typeck) || errors=1
exit "$errors"

