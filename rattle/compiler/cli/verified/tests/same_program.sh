#!/bin/sh
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# The program that a script ran before anything was proved has to be the one with the verdict, byte for byte.
if [ {ran} -ef {program} ]; then
  echo "error: both names lead to one file, so this compares nothing"
  exit 1
fi
cmp {ran} {program} && exit
echo "error: the script ran another program than the one that is proved, so it says nothing of that one"
exit 1
