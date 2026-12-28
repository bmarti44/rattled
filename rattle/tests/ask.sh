#!/bin/bash
# ask.sh MINUTES OPTIONS...: why a verdict would refuse each proved program, and then the builds with proofs of those that it
# wouldn't refuse at once. Run in rattle/.
minutes=$1; shift
here=$PWD
query() { bazelisk query --noshow_progress "$1" 2> /dev/null | sort; }
twins='filter("[.](baseline|o3|o3_crates)$", //...)'
query "attr(proved, 1, kind(_binary, //...)) except $twins" > ../programs.txt
query "attr(proved, 1, attr(generator_function, '^program_test$', kind(_binary, //...))) except $twins" > ../tested.txt
query "kind(_hosted_binary, //...)" > ../hosted.txt
wc -l ../programs.txt ../tested.txt ../hosted.txt
echo "== MIR"
bazelisk build --noshow_progress --norun_validations --keep_going --output_groups=mir "$@" --target_pattern_file=../programs.txt > ../built.txt 2>&1 || true
tail -n 3 ../built.txt
root=$(bazelisk info "$@" execution_root 2> /dev/null)
while read -r label; do
  name=${label##*:}
  mapfile -t mir < <(bazelisk cquery "$@" --output=files --output_groups=mir "$label" 2> /dev/null < /dev/null)
  if [ "${#mir[@]}" = 0 ]; then echo "NO MIR $label"; continue; fi
  if (cd "$root" && "$here/build/rattle" refused --crate-name "${name%%.*}" --output /tmp/why "${mir[@]}") 2> /tmp/said < /dev/null; then
    if [ -s /tmp/why ]; then echo "REFUSED $label: $(head -n 1 /tmp/why)"; else echo "FINE $label"; fi
  else
    echo "FAILED $label: $(grep -m 1 error /tmp/said | cut -c 1-200)"
  fi
done < ../programs.txt > ../answers.txt
cut -d' ' -f1 ../answers.txt | sort | uniq -c
grep -v "^FINE\|starts a thread" ../answers.txt | cut -c 1-330
sed -n 's/^FINE //p' ../answers.txt | grep -xFf ../tested.txt > ../to-prove.txt
wc -l ../to-prove.txt
echo "== with proofs, $(date -u +%H:%M)"
timeout --signal=INT "${minutes}m" bazelisk build --noshow_progress --norun_validations --keep_going --output_groups=verdict \
  --build_event_json_file=../events.json "$@" --target_pattern_file=../to-prove.txt > ../proved.txt 2>&1
echo "status $?, $(date -u +%H:%M)"
python3 - << 'P' > ../results.txt
import json, pathlib, re
done, bad = {}, {}
for line in open("../events.json", encoding="utf-8"):
    e = json.loads(line); i = e.get("id", {})
    if "targetCompleted" in i:
        c = e.get("completed") or {}
        done[i["targetCompleted"]["label"].replace("@@//", "//")] = c.get("success", False)
    if "actionCompleted" in i and not e.get("action", {}).get("success", False):
        a = e["action"]; f = a.get("stderr", {}).get("uri", "").removeprefix("file://")
        text = pathlib.Path(f).read_text(errors="replace") if f and pathlib.Path(f).is_file() else ""
        first = next((l for l in re.sub(r"\x1b\[[0-9;]*m", "", text).split("\n") if l.startswith("error")), text[:200])
        bad[a.get("label") or i["actionCompleted"].get("label")] = (a.get("type"), first[:400], a.get("commandLine", [""])[-1:] and " ".join(a.get("commandLine", []))[:120])
for label in open("../to-prove.txt").read().split():
    print("PROVED" if done.get(label) else "NOT", label, "" if label in done else "(not reached)", bad.get(label, ("", ""))[1] if not done.get(label) else "")
for label, (kind, first, command) in bad.items():
    print("ACTION", label, kind, "|", first, "|", command)
P
cut -d' ' -f1 ../results.txt | sort | uniq -c
grep -v ^PROVED ../results.txt | cut -c 1-420
