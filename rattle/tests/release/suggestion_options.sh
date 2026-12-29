#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Check which steps get the file, and when the runner publishes it. The small command below only records
# the arguments and changes files. suggestions.sh uses the release's compiler and compares the programs.
set -euo pipefail
runner=$(dirname "$0")/../../rattle-run
work=$(mktemp -d)
trap 'rm -rf -- "${work:?}"' EXIT
cp -L "$runner" "$work/rattle-run"
cd "$work"
mkdir -p build/release/library systems/src 'results here'
export XDG_CACHE_HOME=$PWD/cache
echo 'core std' > build/release/crates
echo library > build/release/logic.hashes
for name in core std; do echo library > "build/release/library/$name.theorem"; done
echo 'fn main() {}' > systems/src/main.rt
cat > build/rattle <<'END'
#!/bin/bash
set -euo pipefail
step=$1
printf '%s\n' "$@" > "$step.args"
shift
input='' save='' out=''
while [ $# != 0 ]; do
  case "$1" in
    --output) out=$2; shift ;;
    --save-proofs) save=$2; shift ;;
    --suggested-proofs) input=$2; shift ;;
    --keeps-proofs) exit 7 ;;
  esac
  shift
done
case "$step" in
  theorem)
    [ ! -e "$out.cache" ]
    [ -z "$input" ] || grep -qx arithmetic "$input"
    [ -z "$save" ] || echo arithmetic > "$save"
    [ -z "${EDIT:-}" ] || echo '// another edit' >> systems/src/main.rt
    [ -z "${CHANGED:-}" ] || echo changed > build/release/logic.hashes
    ;;
  verdict)
    [ -z "$input$save" ]
    [ -z "${LATE:-}" ] || echo preserve > "$LATE"
    [ -z "${REFUSED:-}" ] || exit 1
    ;;
  *) exit 6 ;;
esac
echo "$step" > "$out"
END
chmod +x build/rattle

refuses() {
  if ./rattle-run "$@" > out 2> err; then
    echo "should have refused $*"
    exit 1
  fi
}

proofs='results here/new proofs'
other='results here/next proofs'
binary='results here/systems'
run=(--disk-cache=off --output "$binary")
./rattle-run "${run[@]}" --save-proofs "$proofs" systems
grep -qx arithmetic "$proofs"
grep -qx verdict "$binary"
grep -qx -- --save-proofs theorem.args
if grep -q -- --suggested-proofs theorem.args; then exit 1; fi
./rattle-run "${run[@]}" --suggested-proofs "$proofs" --save-proofs "$other" systems
cmp "$proofs" "$other"
grep -qx -- --suggested-proofs theorem.args
grep -qxF -- "$proofs" theorem.args
if grep -q -- '-proofs' verdict.args; then exit 1; fi
./rattle-run "${run[@]}" --suggested-proofs "$proofs" systems
if grep -q -- --save-proofs theorem.args; then exit 1; fi
[ ! -e cache ]

# No other mode takes the new options, and an output cannot replace a proof or name a source.
for option in --unproved --disk-cache=auto --disk-cache=on; do
  refuses "${run[@]}" "$option" --suggested-proofs "$proofs" systems
  grep -q 'need a full proved build' err
done
refuses "${run[@]}" --only main --suggested-proofs "$proofs" systems
refuses "${run[@]}" --save-proofs "$proofs" systems
refuses "${run[@]}" --save-proofs "$binary" systems
refuses "${run[@]}" --save-proofs 'results here/source.rt' systems
refuses --disk-cache=off --output build/program --save-proofs build/rattle.dylib systems
[ ! -e build/rattle.dylib ]
refuses "${run[@]}" --save-proofs elsewhere systems
refuses "${run[@]}" --suggested-proofs "$proofs" systems argument
refuses --disk-cache=off --suggested-proofs "$proofs" systems
ln "$proofs" alias
refuses --disk-cache=off --output alias --suggested-proofs "$proofs" systems
cmp alias "$proofs"
cmp "$proofs" "$other"
rm "$other"

# A failed check, a source edit or a change of tools must leave no program or proofs.
REFUSED=1 refuses "${run[@]}" --save-proofs "$other" systems
[ ! -e "$binary" ] && [ ! -e "$other" ] || exit 1
EDIT=1 refuses "${run[@]}" --save-proofs "$other" systems
grep -q 'sources changed' err
[ ! -e "$binary" ] && [ ! -e "$other" ] || exit 1
CHANGED=1 refuses "${run[@]}" --save-proofs "$other" systems
grep -q 'compiler, its library' err
[ ! -e "$binary" ] && [ ! -e "$other" ] || exit 1

LATE="$other" refuses "${run[@]}" --save-proofs "$other" systems
grep -q 'cannot publish' err
grep -qx preserve "$other"
[ ! -e "$binary" ]
[ ! -e cache ]
