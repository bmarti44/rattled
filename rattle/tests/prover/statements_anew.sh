#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# What a later step reads of a crate gets its meaning from the last check alone, and never from what an earlier one has
# made. The compiler looks at that in each check that has kept a proof. If a statement took something kept, that check
# would begin again from nothing and `again` would name it, so these programs have one of each kind of statement.
source "$(dirname "$0")/session.sh"
first=("${theorem[@]}")

# kept PROGRAM MADE EDITED: from the second check on, MADE is all that isn't kept, and EDITED after an edit of a body.
kept() {
  begins '*'
  edited "nothing, in $1" '// top' '// top' "$2"
  edited "a body, in $1" 'x / 2' 'x / 2 + 0' "$3"
  stops
}

# `main` with a contract, clauses that cite the author's specs, a claim in a body, and hidden parts.
printf 'from Prim.Native.Nat use ℕ, ◌≤◌\nabbrev pub IsBelow : ℕ → ℕ → Type 0\nIsBelow a b = a ≤ b\n' > "$work/Specs.antt"
theorem=("${first[@]}" --spec "Lib.antt=$work/Specs.antt")
cat > "$app" <<'END'
// top
fn low(x: u8) -> u8 ensures { specs.IsBelow result x } { x / 2 }
pub struct Even { n: u8, ghost even: { n % 2 ≡ 0 } }
impl core::marker::Model for Even { ghost Value = { ℕ }; ghost Even = { λ n. n }; }
pub fn half(it: &Even) -> u8 ensures { specs.IsBelow result it.now } { it.n }
pub fn opaque(x: u8) -> impl Fn(u8) -> u8 { move |it: u8| low(it) }
fn told(x: u8) -> u8 requires { specs.IsBelow x 9 } ensures { result ≡ x } { prove! { x ≤ 9 }; x }
fn main() -> u8 ensures { result ≡ 7 } { low(4); told(7) }
END
kept 'a program' told 'low told'

# A crate of which a verdict takes only what its program reaches. Its items are passed on by themselves.
theorem=("${first[@]}" --sliced)
cat > "$app" <<'END'
// top
fn low(x: u8) -> u8 ensures { result ≤ x } { x / 2 }
pub trait Give { fn give(self) -> u8; }
struct Nine;
impl Give for Nine { fn give(self) -> u8 { let Nine = self; low(9) } }
pub fn giver() -> impl Give { Nine }
static MARK: u64 = 7;
pub fn mark() -> &'static u64 { &MARK }
pub fn through<T: Give>(it: T) -> u8 { it.give() }
END
kept 'a sliced crate' '' low

# The crate's theorem shows what a future with a level of its own hides, so `later` is made anew each time, and its
# definitions alone may stand there.
theorem=("${first[@]}")
cat > "$app" <<'END'
// top
fn low(x: u8) -> u8 ensures { result ≤ x } { x / 2 }
pub async fn plain(x: u8) -> u8 { low(x) }
pub async fn later<level m>(x: u8) -> u8 { x }
END
kept 'a crate with futures' later 'later low'

# The same, with the new definitions of `later` counted as kept ones. Then each check that has a kept proof has to refuse them
# and begin again from nothing. Without this case, nobody would notice if the compiler had stopped looking.
misplaced=', and --misplace changed shown:later'
begins '*' --misplace shown:later
again='Rattle-app-crate-needs.later-tables.@abbrev'
edited 'nothing, with a definition that counts as kept' '// top' '// top' '*'
edited 'a body, with a definition that counts as kept' 'x / 2 + 0' 'x / 2' '*'
again=''
misplaced=''
stops

# A function in machine code, whose proof is by hand. On ARM64 there is none for it here.
if [ "$(uname -m)" = x86_64 ]; then
  cat > "$work/Specs.antt" <<'END'
from RattleAssembly.Body use Body
from RattleAssembly.Notation use mov, rax, rdi, reg, ret
from std.List use [], ◌∷◌

abbrev pub body : Body
body = record { code = [ mov rax (reg rdi), ret ]; Claims = Unit }
END
  cat > "$work/Proofs.antt" <<'END'
from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where
use Rattle.app.crate.assembly as assembly
from RattleAssembly.Machine use performs, returns
from std.Path use refl

pub idle-asm-by_hand {𝓁} : assembly.idle {𝓁}
idle-asm-by_hand _ _ _ _ = record {
  result = tt;
  left = tt;
  is_valid = (tt, tt);
  is_allowed = tt;
  is_only = λ _ _ _ _. (refl, refl);
  computes = record {
    floats_fit = omega;
    runs = λ _ _. performs _ _ (refl, refl) (returns (refl, tt, tt));
  };
}
END
  theorem=("${first[@]}" --spec "Lib.antt=$work/Specs.antt" --antt "Lib.antt=$work/Proofs.antt")
  cat > "$app" <<'END'
// top
#[total]
asm fn idle(_x: u64) for "x86-64-v3" { specs.body } {}
fn low(x: u8) -> u8 ensures { result ≤ x } { x / 2 }
pub fn both(x: u8) -> u8 { idle(1); low(x) }
END
  kept 'a crate with an `asm fn`' '' low
fi

exit $failed
