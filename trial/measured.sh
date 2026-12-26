# Sourced in rattle/, with TRIAL and OUT set.
thp=/sys/kernel/mm/transparent_hugepage
echo "GitHub's machine has:"; cat $thp/{enabled,defrag}; uname -r

# arm off|on|unasked: today's form, the new one, and the new one where the system is left as it is
arm() {
  case $1 in
    off) echo madvise | sudo tee $thp/enabled > /dev/null; unset ANTT_HUGE_PAGES ;;
    on) echo always | sudo tee $thp/enabled > /dev/null; export ANTT_HUGE_PAGES=1 ;;
    unasked) echo madvise | sudo tee $thp/enabled > /dev/null; export ANTT_HUGE_PAGES=1 ;;
  esac
}
counters() { awk '/^(thp_fault_alloc|thp_fault_fallback|compact_stall|compact_fail|pswpout) / { printf "%s ", $2 }' /proc/vmstat; }

# measured NAME ARM COMMAND...: time, processor time and the machine's memory
measured() {
  local name=$1 arm=$2 began before after sampler
  shift 2
  arm "$arm"
  export USAGE=$OUT/usage-$name-$arm.txt
  : > "$USAGE"
  sync
  python3 -I "$TRIAL/sample.py" "$OUT/sample.json" & sampler=$!
  before=$(counters) began=$(date +%s.%N)
  "$@"
  after=$(date +%s.%N)
  kill -TERM $sampler; wait $sampler || true
  python3 -I "$TRIAL/row.py" "$name" "$arm" "$(echo "$after - $began" | bc)" "$USAGE" "$OUT/sample.json" "$before" "$(counters)" | tee -a "$OUT/rows.txt"
}

