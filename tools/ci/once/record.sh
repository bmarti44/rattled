#!/bin/bash
# Stands in for the compiler: runs it, and notes the step, its inputs' and its output's SHA-256, and its status.
status=0
"$REAL" "$@" 2> "/tmp/record.$$" || status=$?
cat "/tmp/record.$$" >&2
line=$1 output= next=
for word in "${@:2}"; do
  if [ "$next" = output ]; then output=$word next=; line+=" OUTPUT"; continue; fi
  [ "$word" != --output ] || next=output
  file=${word#*=}
  if [ -f "$word" ]; then line+=" $(sha256sum < "$word" | cut -c1-16)"
  elif [ "$file" != "$word" ] && [ -f "$file" ]; then line+=" ${word%%=*}=$(sha256sum < "$file" | cut -c1-16)"
  else line+=" $word"; fi
done
made=none
[ ! -f "$output" ] || made=$(sha256sum < "$output" | cut -c1-16)
echo "$status $made $line" >> "$RECORD"
rm -f "/tmp/record.$$"
exit $status
