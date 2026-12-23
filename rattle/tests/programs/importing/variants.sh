# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: what is refused before a verdict, since a clause's variables need names of their own.

# The cases of variants.sh for imports that give terms.

check_importing() {
    local source=importing/src/main.rt

    edit $source 'Room 50' 'Room (25 + 25)'
    proves importing 'an equal term'

    edit $source 'Room 50' 'Room 51'
    fails importing "another term in main's claim" '`main` has goals'

    edit $source 'Room N' 'Room (N + 1)'
    fails importing "another term in a method's contract" 'spare` has goals'

    edit $source '{ result ≡ left' '{ let N = used in result ≡ left'
    fails importing "a clause that binds the generic's name" 'hide what is called `N`'

    edit $source 'N - used' 'let _ = || -> u8 ensures { result ≡ capacity } { N }; N - used'
    proves importing "a closure's clause"

    edit $source 'N - used' 'fn inner<const N: u8>() -> u8 ensures { result ≡ capacity } { N } N - used'
    fails importing "an inner function's own generic" "whose \`N\` isn't in scope"

    local room=Rattle.importing.specs.Room
    edit $source 'fn main' "impl Shelf<1> { ghost { from $room (let it = Self in 1) use capacity };
        fn f() { let _ = || ensures { capacity ≡ 1 } {}; } } fn main"
    fails importing "a closure's own Self" "whose \`Self\` isn't in scope"

    edit $source 'fn main' "trait Holds<T> { ghost { from $room (let it = T in 1) use capacity };
        fn f() { static F: fn(u8) = |T: u8| ensures { capacity ≡ 1 } {}; } } fn main"
    fails importing "a parameter of a static's closure" "whose \`T\` isn't in scope"
}
