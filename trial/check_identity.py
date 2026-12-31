# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Check a separately recorded Linux compiler identity against both test outputs."""
import hashlib
import json
import re
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
PIN = '6bf6f1ce7cfebc87d79baa7ac499e54174dc9f5b'
MANIFEST = 'bf292f58ea4776e310f78ff4a6f79d7d5a95dc46ee8497dc58070d06c9549c4b'

def require(value, why):
    if not value:
        raise ValueError(why)

def verify(receipt, logs):
    require(hashlib.sha256((D/'qualification.json').read_bytes()).hexdigest()==MANIFEST,
            'qualification manifest drift')
    require(receipt.get('base')==PIN and receipt.get('manifest_sha256')==MANIFEST,
            'build receipt does not identify this source set')
    expected = receipt.get('compiler_sha256','')
    require(isinstance(expected,str) and re.fullmatch('[a-f0-9]{64}',expected),
            'expected SHA-256 of the patched Linux compiler from the build record')
    for name in ('advice','authors_files'):
        rows = [line for line in logs[name].splitlines() if line.startswith('return-order-v1 ')]
        require(rows==['return-order-v1 '+name+' '+expected],name+' has missing, ambiguous or wrong compiler identity')
    observed = logs['authors_files'].splitlines()
    cursor = 0
    for tactic in ('grind','grind_qf'):
        for line in [
            f'keep plain before {tactic}: made:, moved:, fixed:, again:, ok',
            f'refuse plain with {tactic} first: made: plain, moved:, fixed:, again: plain, failed',
            f'restore plain after {tactic}: made: plain, moved:, fixed:, again:, ok']:
            require(observed.count(line)==1 and line in observed[cursor:],'missing, repeated or out-of-order session line '+line)
            cursor=observed.index(line)+1
    return expected

if __name__=='__main__':
    if len(sys.argv)!=4:
        raise SystemExit('usage: check_identity.py BUILD_RECEIPT.json ADVICE_TEST.log AUTHORS_FILES_TEST.log')
    receipt = json.loads(Path(sys.argv[1]).read_text())
    logs = {name:Path(source).read_text() for name,source in zip(('advice','authors_files'),sys.argv[2:])}
    print('Source and test identities match',verify(receipt,logs))
    print('Both actual test exit statuses must independently be successful.')
