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
  export LIBRARY=$(gh api "repos/$GITHUB_REPOSITORY/actions/artifacts/$ARTIFACT" --jq '{id,digest,run:.workflow_run.id} | @json')
  [[ $(jq -r .run <<< "$LIBRARY") == "$GITHUB_RUN_ID" ]]
  if [[ $PART == 3 ]]; then
    LIBRARY=$(jq -c '.digest="sha256:damaged"' <<< "$LIBRARY")
  fi
  /usr/bin/time -f "GET $PART %e elapsed" python3 tools/ci/shared_library.py get
  exit
fi
case $PART in
  4) [[ $CHECKED == record && ! -e rattle/build/checked ]] ;;
  1|2) [[ $CHECKED == share && -d rattle/build/checked ]] ;;
  3) [[ -z $CHECKED && ! -e rattle/build/checked ]] ;;
  *) exit 1 ;;
esac
case $PART in
  1|4) targets=(//tests/programs:variants_test --test_env=VARIANTS=9/18) ;;
  2) targets=(//compiler/resolve:resolve_test //compiler/typeck:typeck_test) ;;
  3) targets=(//tests/unproved:checks_test) ;;
esac
/usr/bin/time -f "PROVE $PART %e elapsed" tools/ci/tests.py "$PART" 4 \
 --cache_test_results=no ${CHECKED:+"--define=checked=$CHECKED"} "${targets[@]}"
/usr/bin/time -f "LIST $PART %e elapsed" python3 tools/ci/shared_library.py collect "$PART"
case $PART in
  1) python3 trial/records.py keep "$PART" ;;
  4) python3 trial/records.py record "$PART" ;;
esac
