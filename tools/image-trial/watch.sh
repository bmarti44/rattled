#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Keep Cargo's stdout/stderr pipes live. It starts the next crate as soon as metadata is ready.
set -euo pipefail
here=$(dirname "$0")
crate=probe
if [[ ${2:-} == --crate-name ]]; then crate=$3; fi
if [[ $crate == antt_elab || $crate == image || $crate == antt_facade ]]; then
    for arg; do
        case $arg in
            --emit=*|opt-level=*|*linker-plugin-lto*|*bitcode*|*codegen-units*|*lto=*|*target-cpu=*|*overflow-checks*|*panic=*|*import-instr-limit=*|*opt-disable=*)
                printf '%s\n' "$arg" ;;
        esac
    done > "$here/$crate.flags"
    set -- "$@" -Ztime-passes
    # Cargo needs the metadata events from rustc. Don't buffer them in the log.
    exec 2> >(tee "$here/$crate.stderr" >&2)
fi
exec /usr/bin/time -a -o "$here/rustc" -f "$(date +%s.%N) $crate %e %U %S %M %x" "$here/for-musl.sh" "$@"
