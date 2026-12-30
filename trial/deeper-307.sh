#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
errors=0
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
}
EOF
bazelisk build --noshow_progress --norun_validations //tests/dialect/late_casts:late_casts
bazel-bin/tests/dialect/late_casts/late_casts | tee ../actual
paste -sd, ../actual
printf '%d\n' 3 2 3 3 1 3 3 1 3 3 3 3 > ../rust100
cmp ../rust100 ../actual || diff -u ../rust100 ../actual || errors=1
sed -i '/^fn main() {/a\    let _: &[u8] = plain(&[1u8, 2] as &_) as &[u8];' "$file"
bazelisk build --noshow_progress --norun_validations //tests/dialect/late_casts:late_casts || errors=1
exit "$errors"
