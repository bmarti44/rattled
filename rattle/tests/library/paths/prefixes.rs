// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Code for Windows' paths compiles, and no path on Linux has a prefix.

use std::ffi::OsStr;
use std::path::{Component, Path, Prefix};

fn drive(path: &Path) -> Option<char> {
    match path.components().next()? {
        Component::Prefix(ref prefix) => match prefix.kind() {
            Prefix::Disk(letter) | Prefix::VerbatimDisk(letter) => Some(letter as char),
            Prefix::UNC(server, _) | Prefix::VerbatimUNC(server, _) => server.to_str()?.chars().next(),
            _ => None,
        },
        _ => None,
    }
}

fn main() {
    for path in ["C:\\a", "\\\\?\\C:\\a", "\\\\server\\share", "/a", ""] {
        assert_eq!(drive(Path::new(path)), None);
    }

    let (server, share) = (OsStr::new("server"), OsStr::new("share"));
    assert!(Prefix::VerbatimUNC(server, share).is_verbatim() && Prefix::VerbatimDisk(b'C').is_verbatim());
    assert!(!Prefix::UNC(server, share).is_verbatim() && !Prefix::DeviceNS(server).is_verbatim());
    assert!(Prefix::Verbatim(share) < Prefix::Disk(b'C') && Prefix::Disk(b'C') == Prefix::Disk(b'C'));
    assert_eq!(format!("{:?}", Prefix::UNC(server, share)), "UNC(\"server\", \"share\")");
}
