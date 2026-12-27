# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: long steps say how far they are, and may run beside others.

# Steps that run antt, each in a process of its own. The folder is a project named Build, and each module
# begins with the file that `imports` names.

export LC_ALL=C ANTT=${ANTT:-antt} JOBS=${JOBS:-8}
((JOBS > 0)) || { echo "error: JOBS has to be at least 1" >&2; exit 2; }

# A copy of antt takes a byte from this pipe and puts it back as it ends, so that $JOBS run at once, whoever starts them.
exec 9<> <(:)
printf "%${JOBS}s" >&9

# define NAME TYPE [MODULE...]: makes the term on the standard input the value of a module.
define() {
  local name=$1 type=$2
  shift 2
  { cat "$imports"
    for module; do echo "from Build.$module use value as $module"; done
    printf 'abbrev pub value : %s\nvalue = ' "$type"; tr -d '\n'; echo
  } > "$name.new"
  mv "$name.new" "src/$name.antt"
  grep -qx "pub mod $name" src/Lib.antt || echo "pub mod $name" >> src/Lib.antt
}

# evaluate NAME TYPE [MODULE...]: prints the value of the term on the standard input to NAME.
evaluate() {
  local status=0
  if [ -e "$1" ]; then cat > /dev/null; return; fi
  define "Step$1" "${@:2}"
  read -rN 1 -u 9
  ${TIME:-} "$ANTT" nf --whole --step-limit 400000000000 --memory-limit 256GiB \
    ${room:+--process-memory $room} "src/Step$1.antt" value > "$1.out" 2> "$1.log" || status=$?
  printf ' ' >&9
  [ $status = 0 ] || { cat "$1.log" >&2; exit 255; }
  if grep -o '^record {failures = [^[][^;]*' "$1.out" >&2; then exit 255; fi
  mv "$1.out" "$1"
}

# each FUNCTION: calls it on every line of the standard input, as soon as it comes. A call that fails is made again, by
# half as many jobs with twice the memory, and at last alone. It says how far it is after each 50 calls.
each() {
  local jobs=$JOBS gibibytes=${JOB_MEMORY:-4} from=/dev/stdin
  for (( ; jobs > 1; jobs /= 2, gibibytes *= 2)); do
    : > ended
    tee calls < $from | room=${gibibytes}GiB xargs -P $jobs -I {} \
      bash -c "bash -euo pipefail -c '$1 {}' 2>> errors || echo '{}'; tell $1" > again
    mv again failed
    from=failed
  done
  : > ended
  tee calls < $from | xargs -I {} bash -euo pipefail -c "$1 {}; tell $1"
}

tell() {
  local count
  echo >> ended
  count=$(wc -l < ended)
  ((count % 50)) || echo "  $1: $count of $(wc -l < calls)" >&2
}

list() { for term; do printf '%s ∷ ' "$term"; done; echo '[]'; }

export -f define evaluate tell
