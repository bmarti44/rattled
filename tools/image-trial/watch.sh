#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Keep Cargo's stdout/stderr pipes live. It starts the next crate as soon as metadata is ready.
set -euo pipefail
here=$(dirname "$0")
# Record the arguments after the real wrapper, immediately before rustc.
if [[ ${2:-} != --observed ]]; then
    exec "$here/for-musl.sh" "$0" "$1" --observed "${@:2}"
fi
set -- "$1" "${@:3}"
crate=probe
if [[ ${2:-} == --crate-name ]]; then crate=$3; fi
if [[ $crate == antt_elab || $crate == antt_judge || $crate == image || $crate == antt_facade ]]; then
    for arg; do
        case $arg in
            --emit=*|opt-level=*|*linker-plugin-lto*|*bitcode*|*codegen-units*|*lto=*|*target-cpu=*|*overflow-checks*|*panic=*|*import-instr-limit=*|-Cllvm-args=*|-Cprofile-use=*)
                printf '%s\n' "$arg" ;;
        esac
    done > "$here/$crate.flags"

fi
exec /usr/bin/time -a -o "$here/rustc" -f "$(date +%s.%N) $crate %e %U %S %M %x" "$@"
