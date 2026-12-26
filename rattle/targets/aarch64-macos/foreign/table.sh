#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# table.sh LIBRARIES.rt VARIADIC.txt: the compiler's table has the same functions and numbers as the list.
set -euo pipefail

sed -nE 's/^ *"(.+)" => Some\(([0-9]+)\),$/\1 \2/p' "$1" | diff "$2" -
