#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: it says that `core` has a proof.

# Checks that explain writes the chosen functions' MIR, with the names that the given files have.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/src/lib.rt")
mkdir -p "$1"
cd "$1"

"$rattle" interface --crate-name core --proved --library-crates core --output core.rti --codegen-output core.rtc "$core"
"$rattle" mir --crate-name core --proved --library-crates core --output core.rtm "$core"
cat > app.rt <<'END'
pub struct Pair { low: u8, high: Option<u8> }
fn twice(n: u8) -> u8 { n + n }
fn by_case(n: u8) -> u8 {
    match n {
        0 => 5,
        1 | 2 => twice(n),
        _ => 7,
    }
}
fn by_test(it: &Pair) -> u8 {
    if it.low > 3 { it.low } else { it.high.unwrap_or(4) }
}
fn main() -> u8 { by_case(1) + by_test(&Pair { low: 1, high: None }) }
END
"$rattle" mir --crate-name app --interface core.rti --codegen-interface core.rtc --output app.rtm app.rt

# explain OUTPUT ARGUMENT...
explain() {
    "$rattle" explain --crate-name app --output "$@"
}

explain found --only app::by_ app.rtm core.rtm
diff - found << 'END'
fn app::by_case
  generics: Generics { parameter_count: 0, terms: [] }
  parameters: [Int(U8)]
  result: Int(U8)
  variables: [Int(U8), Int(U8), NonNull, NonNull, Usize, Int(U32), Unit, RawPointer, NonNull, NonNull]
  entry: Start
  body:
    Assign(2, Operand(Copy(0)))
    Switch(Copy(2), [Arm { keys: [0], body: .. }, Arm { keys: [1, 2], body: .. }], ..)
    case [0]
      Assign(1, Operand(Constant(Int(U8), 5)))
    case [1, 2]
      Call(1, Function(app::twice, []), [Copy(0)])
    else
      Assign(1, Operand(Constant(Int(U8), 7)))
    Return(Copy(1))
fn app::by_test
  generics: Generics { parameter_count: 0, terms: [Named(app::Pair, []), Type(Int(U8)), Named(core::option::Option, [1]), Impl(core::ops::impl-Drop-for-T, [1])] }
  parameters: [NonNull]
  result: Int(U8)
  variables: [Int(U8), Bool, Int(U8), Term(2), NonNull, NonNull, Usize, Int(U32), Unit, RawPointer, NonNull, NonNull]
  entry: Start
  body:
    Assign(3, Load(Place { pointer: Copy(0), ty: Term(0), projections: [Field(0, 0)] }))
    Assign(2, Binary(Gt, Int(U8), Copy(3), Constant(Int(U8), 3)))
    Cond(Copy(2), .., ..)
      Assign(1, Load(Place { pointer: Copy(0), ty: Term(0), projections: [Field(0, 0)] }))
    else
      Assign(4, Load(Place { pointer: Copy(0), ty: Term(0), projections: [Field(0, 1)] }))
      Call(1, Function(core::option::impl-Option-T-2::unwrap_or, [Known(1), Known(3)]), [Copy(4), Constant(Int(U8), 4)])
    Return(Copy(1))
END

# Without core's file, its names are missing. Without a prefix, all functions are there.
explain all app.rtm
grep -q 'ItemId { hash: [0-9]* }' all
grep '^fn' all | sort | diff - <(printf 'fn app::%s\n' by_case by_test main twice)

if explain none --only app::by_nothing app.rtm 2> errors; then exit 1; fi
grep -q 'no function' errors
