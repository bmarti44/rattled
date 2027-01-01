#!/bin/bash
set -euo pipefail
[ -s {crates} ] && [ -s {paths} ]
while read -r path; do [ -s "$path" ]; done < {paths}
status=0
{program} || status=$?
[ $status = 200 ] || [ $status = 201 ] # the second is the older program's
echo "the script ran a program of $(stat -c %s {program}) bytes"
cp {program} "$1"
