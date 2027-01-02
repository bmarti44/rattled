# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Checksums from variants409/formats.py. Also use Linux's installed xxHash."""
import ctypes
import hashlib
import re
import struct
from functools import lru_cache
from pathlib import Path

U64=struct.Struct('<Q')
def need(ok, message):
    if not ok:
        raise ValueError(message)

def framed(h,b):
    h.update(U64.pack(len(b)))
    h.update(b)

def framed_digest(*values):
    h=hashlib.sha256()
    for b in values:
        framed(h,b)
    return h.digest()

@lru_cache(maxsize=1)
def xxlib():
    # Locally installed xxHash entry point used only for format checks.
    api=ctypes.CDLL('libxxhash.so.0').XXH64 if Path('/proc/sys/kernel').exists() else ctypes.CDLL('/opt/homebrew/lib/libzstd.dylib').ZSTD_XXH64
    api.argtypes=[ctypes.c_char_p,ctypes.c_size_t,ctypes.c_uint64]
    api.restype=ctypes.c_uint64
    need(api(b'',0,0)==0xef46db3751d8e999,'XXH64 test vector')
    return api

def xx(b):
    return xxlib()(b,len(b),0)

def digits(n):
    return f'{n:016x}'.encode()

def artifact(data,kernel,expected=None):
    """Return the full non-build profile, with a verified AnTT 98 seal and both checksums."""
    def one(f):
        start=data.index(b'\n--@ '+f+b' ')+1
        end=data.index(b'\n',start)+1
        return start,end,data[start+5+len(f):end-1]
    first=b'--@ antt-checked 98\n'
    need(data.startswith(first+b'--@ seal '),'unexpected AnTT version')
    _,s2,stamp=one(b'seal')
    ks,ke,k=one(b'kernel')
    need(ks==s2 and k==kernel,'AnTT library/CLI mismatch')
    _,_,module=one(b'module')
    if expected is not None:
        need(module==expected,('module mismatch',module,expected))
    hs,he,h=one(b'head')
    ds,de,dg=one(b'digest')
    bs,be,n=one(b'body')
    need(ke<hs<he<=ds<de==bs and n==str(len(data)-be).encode(),'AnTT length')
    need(h==b'xxh64:'+digits(xx(data[:hs])),'AnTT head checksum mismatch')
    need(data[he:ds].startswith(b'--@ interface '),'AnTT missing interface')
    body=data[be:]
    seal=hashlib.sha256()
    framed(seal,first)
    # antt-formats/src/envelope.rs, original lines in order, interface last.
    head=data[s2:hs]
    interface=data[he:ds]
    for line in head.splitlines(keepends=True):
        need(line.startswith(b'--@ '),'header framing')
        framed(seal,line)
    framed(seal,interface)
    framed(seal,body)
    need(seal.hexdigest().encode()==stamp,'AnTT seal mismatch')
    shown=re.search(rb'^--@ shows (\d+)$',head,re.M)
    read=re.search(rb'^--@ reads complete \d+ (\d+)$',head,re.M)
    shows=int(shown[1]) if shown else 0
    end=len(body)-(int(read[1]) if read else 0)
    need(0<=end-shows<=end<=len(body),'AnTT shows or reads')
    check=data[:ds]+data[bs:be]+body[:end-shows]+body[end:]
    need(dg==b'xxh64:'+digits(xx(check)),'AnTT file digest')
    return framed_digest(data[ke:hs],interface,body)
