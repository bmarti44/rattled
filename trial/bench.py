# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Use the implementation under test to generate a two-message trial only.
Interleave four-round groups with independent state, schedule and input."""
from pathlib import Path
import re,subprocess,sys
def blocks(text,a,b):
    return text[text.index(a):text.index(b,text.index(a))]
def x86(src):
    fn=blocks(src,'fn by_sha_ni(', '\n}\n')
    start=blocks(fn,'    use std::arch','    // \x60sha256rnds2\x60')
    init=blocks(fn,'    let [a, b, c, d, e, f, g, h]', '    // (for ')
    pre=blocks(fn,'    let reverse','    for block')
    schedule=blocks(fn,'        let (abef_before','        // rounds')
    macros=blocks(fn,'        // rounds','        four_rounds!(0')
    main=blocks(fn,'        four_rounds!(0','\n    }')
    end=fn[fn.index('    *state ='):]
    def twin(item):
        return re.sub(r'\b(abef|cdgh|abef_before|cdgh_before|block|w[0123]|four_rounds)\b',r'\1_b',item)
    return f'''
#[cfg(target_arch="x86_64")]
#[target_feature(enable="sha,sse2,ssse3,sse4.1")]
pub fn pair(states:&mut [[u32;8];2], aa:&[[u8;64]],bb:&[[u8;64]]) {{
    let [state,other]=states;
    {start}
    {init}
    {twin(init).replace('*state','*other')}
    {pre}
    for (block,block_b) in aa.iter().zip(bb) {{
        {schedule}
        {twin(schedule)}
        {macros}
        {twin(macros[:macros.index('        // the next four')])}
        {chr(10).join(line if ('for sixteen' in line or '}' in line) else line+chr(10)+twin(line) for line in main.splitlines())}
    }}
    {end}
    {twin(end).replace('*state','*other')}
}}
'''
def arm(src):
    if 'fn by_sha2(' not in src:
        return '#[cfg(target_arch="aarch64")] pub unsafe fn pair(_: &mut [[u32;8];2],_:&[[u8;64]],_:&[[u8;64]]) {unreachable!()}\n'
    return Path(__file__).with_name('arm_pair.rs').read_text()
def install(dest,rev):
    dest.mkdir(exist_ok=True)
    for name,folder in [('sha_ni','third_party/sha2/crates/antt-appendvec'),('hash','third_party/xz/crates/antt-bytes'),('checksum','crates/antt-bytes')]:
        path=f'antt/{folder}/src/{name}.rs'
        data=Path(path).read_text() if rev=='work' else subprocess.check_output(['git','show',rev+':'+path],text=True)
        if name=='sha_ni':
            data+='\n// Changed by the Rattled project for this two-stream comparison only.\n'+x86(data)+arm(data)
        (dest/(name+'.rs')).write_text(data)
    (dest/'main.rs').write_bytes(Path(__file__).with_name('bench.rs').read_bytes())
if __name__=='__main__':
    install(Path(sys.argv[1]),sys.argv[2])
