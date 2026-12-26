# Sourced: runs forms of assemble.sh, each from the same folder as the last step of stage 0 left it.
# $STATE is a tar of build/stage1 or build/trial, $FOLDER the folder with the module Whole.
restore() {
  cd "$ROOT"
  rm -rf "$FOLDER" "$ANTT_CACHE_DIR"
  tar -I zstd -xf "$STATE"
  cd "$FOLDER"
}
# run NAME SCRIPT [VARIABLE=VALUE...]: from the clean folder, and keeps what is compared.
run() {
  local name=$1 script=$2 began kept=$OUT/$1
  shift 2
  mkdir -p "$kept"
  export USAGE=$kept/usage.txt
  mark "$name: $script $*"
  restore
  began=$(date +%s)
  env "$@" "$ROOT/bootstrap/$script" made 2>&1 | stamp | tee "$kept/log.txt" || { tail -n 40 errors || true; return 1; }
  mark "$name took $(($(date +%s) - began)) s"
  cp items stubs Layout "$kept"
  cp Count made "$kept"
  python3 -I "$TRIAL/places.py" . > "$kept/places"
  [ ! -s errors ] || { echo "calls that failed:"; head -c 3000 errors; cp errors "$kept"; }
  sums | tee "$kept/usage.md"
  sha256sum items stubs made
}
# same A B: items, addresses and executable are equal.
same() {
  cmp "$OUT/$1/items" "$OUT/$2/items" && cmp "$OUT/$1/made" "$OUT/$2/made" && cmp "$OUT/$1/places" "$OUT/$2/places" && echo "$1 and $2: items, addresses and executable are the same"
}
# merged COUNT: a new $STATE in which each module of MIR has what COUNT have now, and which AnTT has loaded once.
merged() {
  local cuts here=$ROOT/reference/stage0 limits
  restore
  cuts=($(python3 -I "$TRIAL/merge.py" . "$1"))
  while read -r _ _ name; do [ ! -e "src/$name.antt" ] || echo "pub mod $name"; done < src/Lib.antt > Lib.new
  mv Lib.new src/Lib.antt
  eval "$(sed -n '/^search() {/,/^}/p; /^limits=/p' "$here/stage0.sh")"
  (
    source "$ROOT/bootstrap/modules.sh"
    export imports=$here/imports
    echo "program_of $limits BuiltIn Definers $(cat Main) (λ id. $(search 0 $((${#cuts[@]} - 1))))" |
      define Whole Source BuiltIn Definers $(printf 'Mir%s ' "${cuts[@]:0:${#cuts[@]}-1}")
    export imports=$ROOT/bootstrap/imports USAGE=$OUT/usage-merge.txt
    rm -f Warm*
    echo "first_need Whole" | evaluate Warm 'List String' Whole
    cat Warm
    rm -f Warm* src/StepWarm.antt
  )
  sed -i '/Warm/d' src/Lib.antt
  mark "$((${#cuts[@]} - 1)) modules of MIR"
  cat "$OUT/usage-merge.txt"
  cd "$ROOT"
  STATE=$PWD/../state/merged.tar.zst
  tar -c "${FOLDER#"$ROOT/"}" build/stage1/antt-cache | zstd -q -3 -T0 > "$STATE"
}
# only NAME new|follow [VARIABLE=VALUE...]: the survey alone.
for it in new follow; do
  sed '/^# Writes a module of entries/,$d; s/lines < 1000 ? 1000/lines < ${LEAST:=1000} ? LEAST/' "$TRIAL/assemble-$it.sh" > "bootstrap/survey-$it.sh"
  grep -q LEAST "bootstrap/survey-$it.sh"
  chmod +x "bootstrap/survey-$it.sh"
done
only() {
  local name=$1 script=survey-$2.sh began kept=$OUT/$1
  shift 2
  mkdir -p "$kept"
  mark "$name: $script $*"
  restore
  export USAGE=$kept/usage.txt
  began=$(date +%s)
  env "$@" "$ROOT/bootstrap/$script" made 2>&1 | stamp > "$kept/log.txt" || { tail -n 20 "$kept/log.txt"; tail -n 20 errors; return 0; }
  mark "$name took $(($(date +%s) - began)) s, $(grep -c 'survey:' "$kept/log.txt") rounds: $(sed -n 's/.*survey: \([0-9]*\) items/\1/p' "$kept/log.txt" | paste -sd' ')"
  cp items "$kept"
  [ ! -s errors ] || head -c 2000 errors
  sums | tee "$kept/usage.md"
  sha256sum items
}
