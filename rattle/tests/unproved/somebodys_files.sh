#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks that no step costs somebody a file: one that lies at an output when the step begins, comes to lie there while it
# runs, or does so between two requests of a session. Each is compared with what it was, by itself.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
here=$(dirname "$(realpath -s "$0")")
mkdir -p "$1"
cp -rL "$here/../../library/core/src" "$1/core_source"
cd "$1"
core=core_source/lib.rt
sed -i '1s/^/#![allow(unproved_code)] /' "$core"
echo 'fn main() -> u8 { 7 }' > app.rt
step() { "$rattle" "$1" --library-crates core "${@:2}"; }
step interface --crate-name core --output core.rti --codegen-output core.rtc "$core"

failed=
fail() { echo "$*"; cat errors; failed=1; }

# put FILE [TEXT], and then stays FILE [TEXT]: it is still that file, and it may go now.
put() { rm -f "$1" && printf '%s\n' "${2-kept at $1}" > "$1"; }
stays() {
    if [[ ! -f $1 || -L $1 ]] || ! printf '%s\n' "${2-kept at $1}" | cmp -s - "$1"; then fail "$1 isn't as it was"; fi
    rm -f "$1"
}

# refused FILE STEP ARGUMENT...: FILE is among the step's outputs, so it doesn't begin.
refused() {
    put "$1" "${text-kept at $1}"
    ! step "$2" --crate-name app "${@:3}" 2> errors < /dev/null || fail "$2 began over $1"
    grep -qF "writing $1 would overwrite a file that isn't an earlier output" errors || fail "$2 has no word for $1"
    stays "$1" "${text-kept at $1}"
}

# Each step that writes, whatever else it is given. It looks before it reads anything, so nothing has to be there.
build=(build --unproved "core=$core" "app=app.rt,core")
for step in interface codegen-interface mir bodies object export imports contracts theorem typing verdict; do
    refused out $step --output out app.rt
done
refused out link --unproved --output out app.object
refused out.rtc interface --output out --codegen-output out.rtc app.rt
refused out.rtg bodies --output out --export-output out.rtg app.rt
refused out "${build[@]}" --output out
refused out "${build[@]}" --output out --incremental
for beside in axioms left_out; do refused out.$beside verdict --output out app.rt; done
for beside in below layouts records; do refused out.$beside contracts --output out app.rt; done
refused out typing --sliced --output out app.rt
refused out verdict --mir --output out app.rt
refused out.rs shims --output out.rs app.rt
refused out shims --output out app.rt

# A verdict looks at the outputs of each executable before it takes the first one away.
step "${build[@]}" --crate-name app --output first 2> /dev/null
cp first before
for name in second{,.axioms,.left_out} third; do
    refused $name verdict app.rt --output first --each --output second --each --output third
    cmp first before || fail "$name: the first output is gone"
done

# A text can begin like a file of a compiler.
for text in 'rattle --library-crates core' 'rattle 0123456789abcdef notes' 'rattle 0123456789abcdeg mir' 'rattle' $'passed\nby all'; do
    refused out interface --output out app.rt
    refused out "${build[@]}" --output out
done
text='passed by everyone' refused out typing --sliced --output out app.rt
# Notes can begin like a list.
for text in 'functional tests' 'function keys to learn' 'type the following' 'constant reminder' 'impl app::It for app::Other' $'type app::It\nand more'; do
    refused out.left_out verdict --output out app.rt
done
heading='this verdict is conditional: the checked types rest on these axioms'
for text in 'axiom of choice' '    indented' "$heading"$'\naxiom app.ok\nwhich I doubt' $'\n'"$heading"; do
    refused out.axioms verdict --output out app.rt
done
# A text for a reader replaces any other, but nothing else, and no source by another name that a Mac has for it.
for step in interpret expand explain refused test-list; do
    text=$'caf\351' refused out $step --output out app.rt
    printf 'a\0b\n' > out
    cp out before
    ! step $step --crate-name app --output out app.rt 2> errors || fail "$step began over bytes"
    cmp out before || fail "$step: the bytes have changed"
    echo '// kept' > lib.rs
    ! step $step --crate-name app --output $'lib.r\305\277' app.rt 2> errors || fail "$step began over lib.rs"
    [[ $(< lib.rs) == '// kept' ]] || fail "$step: lib.rs has changed"
done
rm -f out lib.rs

# takes FILE STEP ARGUMENT...: what lies there may go.
takes() { step "$2" --crate-name app "${@:3}" 2> errors || fail "$2 refuses what lies at $1"; }
# What the step before wrote, of this compiler or another, an empty file, and a link, though not what that leads to.
options=(--interface core.rti --codegen-interface core.rtc)
for before in none own another cut system imports empty link dangling; do
    for it in out out.rtc; do
        case $before in
            another) LC_ALL=C sed '1s/^rattle ................ /rattle 0123456789abcdef /' "$it" > new && mv new "$it" ;;
            cut) head -c 100 "$it" > new && mv new "$it" ;;
            system) printf '\317\372\355\376' > $it ;;
            imports) echo '-Xlinker -exported_symbol -Xlinker _main' > $it ;;
            empty) : > $it ;;
            link) put text.$it; ln -sf text.$it $it ;;
            dangling) ln -sf absent $it ;;
        esac
    done
    takes out interface "${options[@]}" --output out --codegen-output out.rtc app.rt
    [[ -f out && ! -L out && -s out && -f out.rtc && ! -L out.rtc && -s out.rtc ]] || fail "$before: there is no new output"
    if [[ $before == link ]]; then stays text.out && stays text.out.rtc; fi
    [[ ! -e absent ]] || fail "it wrote where a link leads"
done
# What an interrupted step left is in nobody's way, and a step that isn't incremental knows nothing of it.
for it in out.0.partial out.partial; do
    put $it
    takes out interface "${options[@]}" --output out app.rt
    stays $it
done
if [[ $OSTYPE == darwin* ]]; then
    # forked FILE WHY STEP ARGUMENT...: on a Mac a file without contents can have a second fork with some.
    forked() {
        : > "$1" && echo kept > "$1/..namedfork/rsrc"
        ! step "$3" --crate-name app "${@:4}" 2> errors || fail "$3 began over a second fork of $1"
        grep -qF "$2" errors || fail "$3 has no word for the second fork of $1"
        [[ $(cat "$1/..namedfork/rsrc") == kept ]] || fail "the second fork of $1 is gone"
        rm -f "$1"
    }
    forked out "writing out would overwrite" interface "${options[@]}" --output out app.rt
    # A text and a list can be empty too.
    forked out "writing out would overwrite" expand "${options[@]}" --output out app.rt
    for it in out.axioms out.left_out; do forked $it "writing $it would overwrite" verdict --output out app.rt; done
    # The path can be too long for that look, and not for the file.
    forked out "can't look at " interface "${options[@]}" --output "$(printf './%.0s' {1..505})out" app.rt

    # What nobody may look at isn't nothing.
    put out
    /bin/chmod +a 'everyone deny readattr' out
    ! step interface "${options[@]}" --crate-name app --output out app.rt 2> errors || fail "it replaced what it can't look at"
    grep -qF "can't look at out: " errors || fail "no word for what it can't look at"
    /bin/chmod -N out
    stays out
    # Nor if that comes in the place of a device right before the step opens it. Most tries end before that, so take a small crate.
    put notes
    echo '#![allow(unproved_code)]' > tiny.rt
    /bin/chmod +a 'everyone deny readattr' notes
    python3 - << 'END' &
import os
rounds = 0
while True:
    os.symlink("/dev/null", "next")
    os.rename("next", "out")
    os.link("notes", "next")
    os.rename("next", "out")
    rounds += 1
    if rounds == 2:
        open("swapping", "w").close()
END
    swaps=$!
    for it in {1..600}; do [[ ! -e swapping ]] || break; sleep 0.1; done
    wrote=0
    for it in {1..400}; do ! step interface --crate-name core --output out tiny.rt 2> errors || wrote=$((wrote + 1)); done
    kill $swaps && wait $swaps 2> /dev/null && status=0 || status=$?
    # It has swapped them to the end, and the steps have seen both.
    [[ -e swapping && $status == 143 ]] || fail "nothing swapped the device and the notes: $status"
    [[ $wrote -gt 0 && $wrote -lt 400 ]] || fail "$wrote of 400 steps wrote to the device"
    /bin/chmod -N notes
    stays notes
    rm -f next out out.*.partial swapping tiny.rt
else
    # Elsewhere no file has a second fork, so a path that leaves no room for its name is as good as any.
    : > out
    takes "a long path" interface "${options[@]}" --output "$(printf './%.0s' {1..2038})out" app.rt
    [[ -s out ]] || fail "there is nothing at the long path"
fi
# A file has another name until it is whole, and that one can be too long.
long=$(printf 'n%.0s' {1..250})
! step interface "${options[@]}" --crate-name app --output $long app.rt 2> errors || fail "it wrote a file with a long name"
grep -qF "the name $long is too long" errors || fail "no word for a name that is too long"
put out
takes out expand "${options[@]}" --output out app.rt
takes out expand "${options[@]}" --output out app.rt
rm out out.rtc
# The lists of an earlier verdict go, also beside another step's output. There a file of somebody's own is in nobody's way.
for step in interface build; do
    printf 'type app::It\nfunction app::main\n' > out.left_out
    printf '%s:\naxiom app.ok\n    see the notes\n' "$heading" > out.axioms
    if [[ $step == build ]]; then words=("${build[@]}"); else words=(interface "${options[@]}" app.rt); fi
    takes lists "${words[@]}" --output out
    if [[ -e out.axioms || -e out.left_out ]]; then fail "$step: a list of another program is still there"; fi
    put out.axioms
    put out.left_out
    takes lists "${words[@]}" --output out
    stays out.axioms
    stays out.left_out
    rm out
done
takes /dev/null interface "${options[@]}" --output /dev/null app.rt

# late FILE STEP ARGUMENT...: FILE comes while the step reads its source, which is a pipe.
late() {
    local writer status=0
    rm -f late.rt "$1" && mkfifo late.rt
    { exec 3> late.rt && put "$1" && echo 'fn main() -> u8 { 7 }' >&3; } &
    writer=$!
    step "$2" --crate-name app "${@:3}" 2> errors || status=$?
    # If the step never opened the pipe, this one still waits for it.
    kill "$writer" 2> /dev/null || true
    wait "$writer" 2> /dev/null || true
    [[ $status != 0 ]] || fail "$2 says nothing of what came to $1"
    grep -q -e "can't write $1: " -e "writing $1 would overwrite" errors || fail "$2 has no word for what came to $1"
    stays "$1"
    if compgen -G "$1.*.partial"; then fail "$2 left its own file"; fi
}
late out interface "${options[@]}" --output out late.rt
late out.rtc interface "${options[@]}" --output out --codegen-output out.rtc late.rt
late out mir "${options[@]}" --output out late.rt
late out bodies "${options[@]}" --output out late.rt
late out.rtg bodies "${options[@]}" --output out --export-output out.rtg late.rt
late out object --baseline "${options[@]}" --output out late.rt
late out build --unproved --output out "core=$core" app=late.rt,core
rm -f late.rt out

# A session, with its program in memory or in a process for each build. Its output is its own only as long as nobody else has
# put a file there.
requests() {
    echo >&"${SESSION[1]}"
    answer=
    read -r -t 60 answer <&"${SESSION[0]}" || true
    [[ $answer == "$1" ]] || fail "the session${options[*]+ with ${options[*]}} answered '$answer' and not '$1'"
}
ends_with() {
    [[ -x app ]] || { fail "there is no program"; return; }
    ./app && status=0 || status=$?
    [[ $status == "$1" ]] || fail "the program ends with $status and not $1"
}
for options in "" "--session-memory 1 --disk-cache=off"; do
    read -ra options <<< "$options"
    echo 'fn main() -> u8 { 7 }' > app.rt
    rm -f app
    coproc SESSION { exec "$rattle" "${build[@]}" --library-crates core --crate-name app --incremental ${options[@]+"${options[@]}"} --output app 2> errors; }
    session=$SESSION_PID
    answer=
    read -r -t 60 answer <&"${SESSION[0]}" || true
    [[ $answer == ok ]] || fail "the session's first answer is '$answer'"
    ends_with 7
    put app
    requests failed
    stays app
    echo 'fn main() -> u8 { 8 }' > app.rt
    requests ok
    ends_with 8

    # The lists of a verdict that wrote here in between are about its own program.
    echo 'function app::main' > app.left_out
    put app.axioms
    requests ok
    [[ ! -e app.left_out ]] || fail "a list of another program is still there"
    stays app.axioms

    # The session moves its old program to this name, and no process uses it.
    put app.partial
    echo 'fn main() -> u8 { 9 }' > app.rt
    if [[ ${#options[@]} == 0 ]]; then
        requests failed
        [[ ! -e app ]] || fail "the program of an earlier text is still there"
    else
        requests ok
        ends_with 9
    fi
    stays app.partial
    requests ok
    ends_with 9
    echo 'fn main() -> u8 { true }' > app.rt
    requests failed
    [[ ! -e app ]] || fail "there is a program after a mistake"
    put app.partial
    echo 'fn main() -> u8 { 10 }' > app.rt
    if [[ ${#options[@]} == 0 ]]; then requests failed; else requests ok; fi
    stays app.partial
    requests ok
    ends_with 10
    input=${SESSION[1]}
    exec {input}>&-
    wait "$session" || true
done

[[ -z $failed ]]
echo passed
