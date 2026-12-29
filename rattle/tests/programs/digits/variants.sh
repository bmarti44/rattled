# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# The cases of variants.sh for the library's functions on digits, and for integers at a place. The first ones break the
# library's bodies, so each crate keeps its contracts, and only these functions are proved again.

# trial CRATE: proves the functions of its module `digits`.
trial() {
    local direct=$(library $1)
    local read=$({ below $1; printf '%s\n' $direct; } | awk 'NF && !seen[$0]++')

    proving_step theorem $1 --trial --only digits- \
        $(outputs interface --interface $direct) $(outputs codegen-interface --codegen-interface $direct) \
        "$here/$1/src/lib.rt" $(outputs contracts --contracts $read) --contracts "$out/$1.contracts" \
        $(antt_files $1/proofs --antt)
}

# breaks TITLE CRATE OLD NEW NAME...: with this edit of `digits`, these answers fail and no other.
breaks() {
    edit $2/src/digits.rt "$3" "$4"
    if trial $2 2> "$work/errors"; then
        echo "$2 proves, and shouldn't: $1"
        return 1
    fi
    diff <(refused | sort -u) <(printf '%s\n' "${@:5}" | sort) || { cat "$work/errors"; return 1; }
    echo "$2 fails:  $1"
    restore
}

check_digits_core() {
    trial core

    breaks 'reading past spaces' core 'digits(text, most' 'digits(text.trim_ascii(), most' digits-read_decimal-returns
    breaks 'reading a number of any size' core 'digits(text, most' 'digits(text, u64::MAX' \
        digits-read_decimal-returns{,-clause-fits}

    breaks 'reading past spaces around hexadecimal digits' core 'digits(text, 16' 'digits(text.trim_ascii(), 16' \
        digits-read_hex_number-returns
    breaks 'reading a hexadecimal number of any size' core '16, most' '16, u64::MAX' \
        digits-read_hex_number-returns{,-clause-fits}
}

check_digits_std() {
    trial std

    breaks "leaving the first digit out, so that 0 writes nothing" std 'split_at(start)' 'split_at(start + 1)' \
        digits-push_decimal-returns
    breaks 'a zero in front' std 'out.extend' "out.push(b'0'); out.extend" digits-push_decimal-returns

    breaks "a byte's low half first" std 'high * 16 + low' 'low * 16 + high' digits-byte_of
    edit std/src/digits.rt 'while index <' 'while index + 1 <'
    breaks 'leaving out an odd digit at the end' std 'len() % 2' 'len() % 1' digits-read_hex{,-returns}
    breaks 'digits in uppercase' std "b'a'" "b'A'" digits-digit_char
    # This breaks `size` too, but the proof already fails at the invariant that the clause rests on.
    breaks 'one digit for a byte below 16' std 'out.push(digit_char(byte / 16));' \
        'if byte > 15 { out.push(digit_char(byte / 16)); }' digits-push_hex-loop-byte-preserved
}

check_digits_word() {
    # The bytes in the wrong order, and then a write one place too far.
    edit digits/word/src/main.rt 'from_be_bytes(copy' 'from_le_bytes(copy'
    refuses digits/word {known_word,word_at}-returns
    edit digits/word/src/main.rt '(packet, at) =' '(packet, at + 1) ='
    refuses digits/word put_word{,-returns-clause-there}
}
