"""margins.py TREE: gives the session tests in TREE two functions that print how far the peak goes past the limit in the two
cases that check it, for each size of the large edit in $EDITS, in MiB. With $TRACE, `margins` also writes down the levels."""
import pathlib, sys
at = pathlib.Path(sys.argv[1]) / "tests/unproved/kept_sessions.sh"
here, text = pathlib.Path(__file__).parent.resolve(), at.read_text()
python = f'"{sys.executable}" -IB'
measure = f'<({python} "{here}/status.py" "$server")'
for path in ('"/proc/$server/status"', "/proc/$server/status"):
    text = text.replace(path, measure)
# A Mac has no such folder, but the lines above have given the cases what they need.
if sys.platform != "linux":
    text = text.replace("    [[ -d /proc/self/task ]] || return 0\n", "").replace("if [[ -d /proc/self/task ]]; then limit=", "if true; then limit=")
one = text.index("    # Only the session's second read gets the large comment.")
two = text.index('    released_memory "$((limit', one)
case = text[one:two]
for old, new in (
    ("    release_build on\n", f"""    [[ -z ${{TRACE-}} ]] || {{ {python} "{here}/trace.py" "$server" "$PWD/../trace-$((comment_bytes >> 20))" & }}
    began=$(date +%s%N); release_build on\n"""),
    ("    until_it has_said 'this session has reached its limit'\n",
     "    until_it has_said 'this session has reached its limit'\n    took=$((($(date +%s%N) - began) / 1000000))\n"),
):
    assert case.count(old) == 1, old
    case = case.replace(old, new)
start = "\nif [[ -n ${CASES-} ]]; then"
assert text.count(start) == 1
text = text.replace(start, f"""
tell_margin() {{
    awk -v limit="$number" -v edit="$comment_bytes" -v way="$1" -v took="$took" '
        /^VmHWM:/ {{ peak = $2 * 1024 }} /^VmRSS:/ {{ held = $2 * 1024 }} /^RssFile:/ {{ files = $2 * 1024 }}
        END {{ printf "edit of %d MiB, %s: peak %.1f MiB, limit %.1f, so %+.1f; it now holds %.1f, %.1f of files; said after %d ms\\n",
            edit / 1048576, way, peak / 1048576, limit / 1048576, (peak - limit) / 1048576, held / 1048576, files / 1048576, took }}' {measure}
}}
margins() {{
    local way=--incremental writer number took began
    for comment_bytes in $(for it in $EDITS; do echo $((it << 20)); done); do
{case}
        tell_margin 'the first answer waits for a line'
        release_memory=$(released_memory) || echo "  the check refuses it: $release_memory"
        end KILL
    done
}}
idle_margins() {{
    local way number took began
    for comment_bytes in $(for it in $EDITS; do echo $((it << 20)); done); do
        measure_small_build
        for way in --incremental --watch; do
            title="idle with $way"
            begin "$way" --disk-cache=off --session-memory="$number"
            built
            below_limit || fail 'the small build reached the limit before the edit'
            cp app.rt longer
            {{ echo; large_comment; }} >> longer
            began=$(date +%s%N)
            mv longer app.rt
            if [[ $way == --incremental ]]; then printf '\\npart of the next request' >&"$input"; fi
            answer 60 > /dev/null
            until_it has_said 'this session has reached its limit'
            took=$((($(date +%s%N) - began) / 1000000))
            sleep 1
            tell_margin "idle with $way"
            end KILL
        done
    done
}}
""" + start, 1)
at.write_text(text)
