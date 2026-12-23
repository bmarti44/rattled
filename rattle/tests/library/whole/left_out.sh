#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# left_out.sh EXPECTED ACTUAL: both name the same items. EXPECTED has reasons too, in lines that start with `#`.
set -euo pipefail
export LC_ALL=C
diff -u <(grep '^[^#]' "$1" | sort) <(sort "$2")
