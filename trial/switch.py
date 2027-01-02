# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Two paths in one private executable. The old bodies come from the pinned baseline."""
from pathlib import Path
import subprocess
import sys

BASE='51d203163d8ddfee8e1acf7bab4550d4b9fff04a'

def pair(root):
    for suffix,name in [('values/src/scope','cut'),('refiner/src/look','answer'),('tactics/src/grind/numbers','run_from')]:
        path=Path('antt/crates/antt-'+suffix+'.rs')
        old=subprocess.check_output(['git','show',BASE+':'+str(path)],text=True)
        new=(root/path).read_text()
        def split(src):
            assert src.count('fn '+name+'(')==1
            at=src.index('fn '+name+'(')
            start=src.index(' {\n',at)+3
            end=src.index('\n    }',start)
            return src[at:start],src[start:end]
        head,body=split(new)
        previous,other=split(old)
        assert head==previous and other!=body
        select="""        static OLD: std::sync::LazyLock<bool> = std::sync::LazyLock::new(|| {
            let old = std::env::var_os("ENGINE_SIDE").as_deref() == Some(std::ffi::OsStr::new("L"));
            // In one write, since another thread can have something to say as well.
            eprint!("{}", if old { "engine-path NAME old\\n" } else { "engine-path NAME new\\n" });
            old
        });
        if *OLD {
OLD_BODY
        } else {
NEW_BODY
        }""".replace('NAME',name).replace('OLD_BODY',other).replace('NEW_BODY',body)
        (root/path).write_text(new.replace(head+body,head+select))


def pages(root):
    path=root/'rattle/bootstrap/image/allocator.rs'
    body=path.read_text()
    for before,after in [
        ('if size == SMALLEST_SPAN {','if size == SMALLEST_SPAN && trial_pages() {'),
        ('unsafe { madvise(start.wrapping_add(LIST_PAGE), size - LIST_PAGE, DONT_NEED) };',
         '''let keep = if trial_pages() { LIST_PAGE } else { 0 };
            unsafe { madvise(start.wrapping_add(keep), size - keep, DONT_NEED) };''')]:
        assert body.count(before)==1
        body=body.replace(before,after)
    # Do not allocate, format a message, lock stderr or call Rust env inside GlobalAlloc.
    # The trial launches a fresh process with a fixed environment for each command.
    path.write_text(body+r"""

fn trial_pages() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| {
        unsafe extern "C" {
            fn getenv(name: *const std::ffi::c_char) -> *const std::ffi::c_char;
            fn write(fd: i32, buf: *const u8, count: usize) -> isize;
        }
        // SAFETY: a static C string, a read-only environment for this process,
        // and a live byte slice for the duration of write.
        unsafe {
            let p = getenv(c"ENGINE_SIDE".as_ptr());
            let on = !p.is_null() && std::ffi::CStr::from_ptr(p) == c"E";
            if !p.is_null() {
                let msg = if on { b"engine-pages E\n" } else { b"engine-pages D\n" };
                write(2, msg.as_ptr(), msg.len());
            }
            on
        }
    })
}
""")

if __name__=='__main__':
    pair(Path(sys.argv[1]))
    pages(Path(sys.argv[1]))
