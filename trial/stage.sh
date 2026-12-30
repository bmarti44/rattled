#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Called only by trial.sh in a new private git archive. Never writes the prepared checkout.
set -euo pipefail
# shellcheck source=/dev/null
source bootstrap/steps.sh
: "${image:?source bootstrap/steps.sh first}"
report=$1
mkdir "$report"
mode=$2
slot=build/"$mode"
mkdir "$slot"
options=()
case "$mode" in
    A) ;;
    B|repeat) options=(-O3 --profile compiler/cli/rattle/profile.txt) ;;
    *) exit 2 ;;
esac
# As in optimize(), with exactly the order of transitive .bodies passed to the ordinary object command.
declare -A below label
for crate in $(crates compiler/cli/rattle); do
    n=$(name "$crate")
    [[ ! -v 'label[$n]' ]]
    label[$n]=$crate
    # shellcheck disable=SC2086 # Bootstrap stores a newline-delimited list of labels.
    below[$crate]=$(for dep in $(dependencies "$crate"); do printf '%s\n' ${below[$dep]:-} "$dep"; done | awk '!seen[$0]++')
done
cp --reflink=auto build/stage3/*.bodies "$slot/"
files=("$slot"/*.bodies)
objects=(build/stage3/*.object)
[[ ${#label[@]} == "${#files[@]}" && ${#label[@]} == "${#objects[@]}" ]]
for n in "${!label[@]}"; do
    [[ -s $slot/$n.bodies && -s build/stage3/$n.object ]]
    case "$n" in
        heap|base|types|statements|proof_terms) ;;
        *) cp --reflink=auto "build/stage3/$n.object" "$slot/" ;;
    esac
done

# Bootstrap object commands use one thread each by default. Run at most four concurrently.
unchecked=$(unchecked build/last)
[[ $unchecked == --unchecked ]]
emit() {
    local unit=$1
    RUN_UNDER="/usr/bin/time -o $report/$unit.time -f %e,%U,%S,%M,%x" \
        optimize_crate build/last "$slot" "${label[$unit]}" "${below[${label[$unit]}]}" "${options[@]}" \
        >"$report/$unit.log" 2>&1
}
start=$EPOCHREALTIME
pids=()
for unit in proof_terms statements types; do emit "$unit" & pids+=("$!"); done
(emit heap; emit base) & pids+=("$!")
status=0
for job in "${pids[@]}"; do wait "$job" || status=$?; done
if ((status != 0)); then tail -n 10 "$report"/*.log; exit "$status"; fi
built=$EPOCHREALTIME
RUN_UNDER="/usr/bin/time -o $report/link.time -f %e,%U,%S,%M,%x" link build/last "$slot" rattle --image "$image"
printf '%s %s %s\n' "$start" "$built" "$EPOCHREALTIME" >"$report/seconds"
# The image is identical. Require the foreign boundary to agree with its stage 2 input.
step build/last "$slot" rattle imports "$slot"/*.object
cmp "$slot/rattle.imports" build/stage2/rattle.imports
(
    cd "$slot"
    sha256sum ./*.object > "$report/objects.sha256"
    sha256sum ./*.bodies > "$report/bodies.sha256"
    sha256sum rattle > "$report/compiler.sha256"
    stat -c '%s' rattle > "$report/bytes"
)
