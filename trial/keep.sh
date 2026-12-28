#!/bin/bash
# Packs what a later run needs to go on from here, in the same folder.
set -euo pipefail
mkdir -p kept
tar -c rattle/build | zstd -q -T0 -3 -o kept/build.tar.zst
ls -l kept
