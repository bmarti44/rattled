#!/usr/bin/env bash
# By the Rattled project. Trial of library sharing on the same compiler in four different jobs.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C
lscpu | grep -E 'Model name|^CPU\(s\):'
if [[ "$1" == take ]]; then
  gh api repos/bmarti44/rattled/actions/artifacts/18219463372/zip > compiler.zip
  echo '1bebd999a14c57115466711bb062ee52aa97d8f9cec7201e06fe05db9913a1ed  compiler.zip' | sha256sum -c
  unzip -q compiler.zip -d compiler
  SHA256=8694600d83ce2413f3d73f76a15cc06c0eaf6509a02e11f0292d8951d5d79211 ANTT=$(sha256sum < compiler/antt|cut -d' ' -f1) tools/ci/take-compiler compiler
  exit
fi
if [[ "$1" == inspect ]]; then
  export LIBRARY='{"run":52702035769,"id":18220777903,"digest":"sha256:5b7f85c0c9347efc8f8179820a00adc1177b59f78273385378cfffb03d319057"}'
  /usr/bin/time -f "GET $PART %e elapsed" python3 tools/ci/shared_library.py get
  exit
fi
if [[ $PART == 4 ]]; then
  [[ $CHECKED == record && ! -e rattle/build/checked ]]
else
  [[ $CHECKED == share && -d rattle/build/checked ]]
fi
case $PART in
  1) targets=(//compiler/resolve:resolve_test //compiler/typeck:typeck_test) ;;
  2) targets=(//tests/verdict:names_test --test_output=all) ;;
  3|4) targets=(//tests/programs:variants_test --test_env=VARIANTS=9/18) ;;
  *) exit 1 ;;
esac
/usr/bin/time -f "PROVE $PART %e elapsed" tools/ci/tests.py "$PART" 4 \
 --cache_test_results=no ${CHECKED:+"--define=checked=$CHECKED"} "${targets[@]}"
/usr/bin/time -f "LIST $PART %e elapsed" python3 tools/ci/shared_library.py collect "$PART"
case $PART in
  1) jq -e 'length >= 1' library-1.json ;;
  2|3)
    jq -e 'length == 0' "library-$PART.json"
    [[ -n $(find -L rattle/bazel-bin/library -name '*.oantt' -print -quit) ]]
    ;;
  4)
    jq -e 'length >= 20' library-4.json
    /usr/bin/time -f 'PACK %e elapsed' python3 tools/ci/shared_library.py pack
    test -s rattle/build/shared-library/checked.tar.zst
    ;;
esac
