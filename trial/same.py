#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Counting and checksum checks only. Extract of opus/terms/t40/same.py, not evidence of equivalence.
import fields as f
import formats
def checked(side,data,kernel,module,bad):
    """A module taken apart, after each of its checksums was made again."""
    try:formats.artifact(data,kernel.encode(),module.encode())
    except ValueError as e:bad.append([f'{side}: checksum or compiler of the module',str(e)])
    lines,rows,items,shown,reads=f.module(data)
    made='sha256:'+formats.framed_digest(b'antt-content-2',lines['exports'][0].split()[1].encode(),shown).hex()
    if lines['content']!=[made]:bad.append([f'{side}: content hash'])
    r=f.reads(reads)
    if int(lines['reads'][0].split()[1])!=sum(map(len,r.values())):bad.append([f'{side}: number of reads'])
    return lines,rows,items,shown,r
