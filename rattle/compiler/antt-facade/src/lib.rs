// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: application.rs is new, and it lists a model's binders and
// antt's own names, and gives its build. A process can hold what its checks load.

//! antt for a host in another language: plain functions over opaque types, numbers and slices.
//!
//! antt builds terms inside callbacks and under branded lifetimes, and neither can cross a language
//! boundary. So a host describes a [`Project`] as data, and [`check`] replays it when antt asks.
//!
//! The host gives each file, snippet and definition a *location id*, a number of its choice that
//! comes back in each [`Error`].

mod application;
mod axioms;
mod check;
mod compute;
mod explain;
mod floors;
mod handles;
mod import_line;
mod imports;
mod interface;
mod levels;
mod library;
mod module;
mod order;
mod outline;
mod packed;
mod packer;
mod parsed;
mod parts;
mod pieces;
mod positions;
mod product;
mod project;
mod records;
mod replay;
mod report;
mod shares;
mod stacks;
mod term;
mod threads;

pub use check::check;
pub use check::held::Stepped;
pub use check::held::from_held;
pub use check::held::hold;
pub use check::held::last;
pub use check::held::serve;
pub use check::held::tell;
pub use import_line::names_in_import;
pub use import_line::whole_paths;
pub use levels::Level;
pub use levels::Levels;
pub use levels::Signature;
pub use library::Files;
pub use module::Fingerprint;
pub use module::Module;
pub use outline::Names;
pub use outline::build;
pub use outline::built_in_names;
pub use outline::given_fields;
pub use outline::named_paths;
pub use outline::public_functions;
pub use outline::public_modules;
pub use packer::Packer;
pub use parsed::Parsed;
pub use parts::Parts;
pub use positions::arguments;
pub use positions::binders;
pub use positions::dotted_names_before;
pub use positions::operator_parts;
pub use product::Product;
pub use product::binds_elsewhere;
pub use product::model_binds_elsewhere;
pub use project::Path;
pub use project::Project;
pub use records::records_length;
pub use report::Error;
pub use report::NO_LOCATION;
pub use report::Report;
pub use term::Fields;
pub use term::Preorder;
pub use term::Term;

/// Who antt says made a generated name or module.
const HOST: &str = "the host";

/// TRIAL.
pub fn trial_is_set(name: &str) -> bool {
    std::env::var_os(name).is_some()
}

/// TRIAL. Says when the process came to this place.
pub fn trial_mark(what: &str) {
    static BEGAN: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    let began = BEGAN.get_or_init(std::time::Instant::now);
    if std::env::var_os("TRIAL_PHASES").is_some() {
        eprintln!("phase\t{what}\t{:.4}", began.elapsed().as_secs_f64());
    }
}

/// Whether `hash` is the SHA-256, in hexadecimal, of the length as 8 little-endian bytes and then
/// the bytes.
pub fn has_hash(bytes: &[u8], hash: &str) -> bool {
    antt_elab::artifact::sha256(bytes).strip_prefix("sha256:") == Some(hash)
}
