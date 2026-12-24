#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

for way in map set; do
  "$1" $way 2>&1 | cat
done 2> /dev/null | diff "$(dirname "$0")/orders.txt" -
