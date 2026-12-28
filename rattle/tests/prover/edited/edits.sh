# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# shellcheck shell=bash disable=SC2034,SC2154 # the variables of those who read this

# The edits of `edited_test`, and of `//tests/release:kept_test`, which proves `low` as a program. Each of them has an `edited`
# of its own, and says in $source, $specs and $proofs where the files of `low` are.

# Applies $edits to the crates in the current folder.
apply() {
  local index file text
  for ((index = 0; index < ${#edits[@]}; index += 3)); do
    file=${edits[index]}
    if [ -z "${edits[index + 1]}${edits[index + 2]}" ]; then
      rm -- "$file"
      continue
    elif [ -z "${edits[index + 1]}" ]; then
      printf '%s\n' "${edits[index + 2]}" > "$file"
      continue
    fi
    text=$(< "$file")
    [[ $text == *"${edits[index + 1]}"* ]] || { echo "$file doesn't have: ${edits[index + 1]}"; return 1; }
    printf '%s\n' "${text//"${edits[index + 1]}"/"${edits[index + 2]}"}" > "$file"
  done
}

each_edit() {
  # Bodies, proofs and definitions, each with its statement as it was.
  most=12
  edited 'another private body' - - $source 'x + 1' '1 + x'
  edited 'a wrong private body' '`one_more` has goals' - $source 'x + 1' 'x + 2'
  edited 'the same, one line further down' '`one_more` has goals' - $source 'x + 1' $'\n    x + 2'
  most=4
  edited 'another proof' - - $proofs 'weaker less = omega' 'weaker less = grind'
  edited 'a wrong proof' 'proofs/Lib.antt' - $proofs 'weaker less = omega' 'weaker less = less'
  edited 'a wrong invariant' '`count` has goals' - low/proofs/Invariants.antt 'now.i ≤ now.limit' 'now.i ≤ now.i'
  edited 'a tactic with a lemma less' '`coded` has goals' - $proofs '(auto, code_is)' '(auto)'
  edited 'another spelling of what proofs see into' - - $specs 'grown n = n + 1' 'grown n = (λ (m : ℕ). m + 1) n'
  edited 'another meaning of it' '`one_more` has goals' - $specs 'grown n = n + 1' 'grown n = n + 2' \
    $specs 'grown n ≡ n + 1' 'grown n ≡ n + 2'
  edited 'another meaning of what they see by a lemma' 'specs/Lib.antt' - $specs 'code n = n + 3' 'code n = n + 4'
  edited 'the same, with the lemma' '`coded` has goals' - $specs 'n + 3' 'n + 4'
  edited 'the same, with the function' - '`eight` has goals' $specs 'n + 3' 'n + 4' $source 'x + 3' 'x + 4'

  # What `high` rests on.
  edited 'a weaker contract' - '`grown` has goals' $source '{ x < result }' '{ x ≤ result }'
  edited 'a stronger contract' - - $source 'pub fn unused() -> u8 {' 'pub fn unused() -> u8 ensures { result ≡ 3 } {'
  edited 'another constant' - '`limit` has goals' $source 'LIMIT: u8 = 10' 'LIMIT: u8 = 9'
  edited 'a wider field that is used' - 'u16' $source 'pub first: u8' 'pub first: u16'
  edited 'a wider field that is not' - - $source 'pub second: u8' 'pub second: u16'
  edited 'two fields in the other order' - - $source $'pub first: u8,\n    pub second: u8' $'pub second: u8,\n    pub first: u8'
  edited 'a new private field' - 'private fields' $source 'pub struct Square {}' 'pub struct Square { side: u8 }'
  edited 'an impl for another type' - - $source 'fn one_more' 'impl Shape for bool { fn sides(&self) -> u8 { 2 } } fn one_more'
  edited 'a wrong one' 'impl-Shape-for-bool-sides' - $source 'fn one_more' \
    'impl Shape for bool { fn sides(&self) -> u8 { 9 } } fn one_more'
  edited 'a method that comes before the one of an impl' - '`corners` has goals' $source 'fn one_more' \
    'impl Square { pub fn sides(&self) -> u8 { 9 } } fn one_more'
  edited 'a function less' - - $source $'pub fn unused() -> u8 {\n    3\n}' ''
  edited 'a function less that is used' - 'grow' $source 'pub fn grow' 'pub fn grew'
  edited 'a new name of a private one' - - $source one_more next_one
  edited 'a new function before the others' - - $source 'fn one_more' 'pub fn added(x: u8) -> u8 ensures { result ≡ x } { x } fn one_more'

  # What a text of `low` means to the texts above that name nothing of it. These are the shapes of upstream's rows C87, C107
  # and C112 (antt/docs/soundness-record.md), in which antt took a stale file.
  edited 'an operator that binds to the other side' - '`folded` has goals' low/specs/Folded.antt infixl infixr
  edited 'one that binds less than others' - - low/specs/Folded.antt 'infixl 65' 'infixl 45'
  edited 'another meaning of the operator' - '`folded_in_specs` has goals' low/specs/Folded.antt 'a + 2 * b' 'a + 3 * b'
  edited 'a set of lemmas with one less' - '`eight` has goals' $specs '(code_is, grown_is)' '(grown_is)'
  edited 'another instance' - '`six` has goals' $specs 'by = 2' 'by = 3'
  edited 'an instance less' - 'specs/Lib.antt' $specs 'instance abbrev' abbrev
  edited 'two instances' - - $specs 'abbrev pub scaled' $'instance abbrev pub unusual : Scale\nunusual = record { by = 3 }\n\nabbrev pub scaled'
  edited 'two lines that apply a module, the other way round' - - $specs \
    $'from Taken 2 use kth as second\npub from Taken 1 use kth' $'pub from Taken 1 use kth\nfrom Taken 2 use kth as second'
  edited 'the same lines, each with the argument of the other' - '`one` has goals' $specs \
    $'from Taken 2 use kth as second\npub from Taken 1 use kth' $'from Taken 1 use kth as second\npub from Taken 2 use kth'
  most=4
  edited 'one of them less' - - $specs $'from Taken 2 use kth as second\n' ''
  edited 'two definitions with one name' 'proofs/Lib.antt' - $proofs $'\nweaker :' $'\nweaker : ℕ\nweaker = 3\n\nweaker :'

  # Which modules there are. The key of each file with an author's text has the names of all that are at the top.
  more=$'from Prim.Native.Nat use ℕ\npub more : ℕ\nmore = 3'
  edited 'a new module' - - $specs 'abbrev pub grown' $'pub mod Another\nabbrev pub grown' low/specs/Another.antt '' "$more"
  edited 'a module less' - - $specs $'pub mod Extra\n' '' low/specs/Extra.antt '' ''
  edited 'a module less that is used' 'specs/Lib.antt' - low/specs/Folded.antt '' ''
  edited "a module with a library's name" "begins a library's path" - \
    $specs 'abbrev pub grown' $'pub mod RattleLanguage\nabbrev pub grown' low/specs/RattleLanguage.antt '' "$more"
}
