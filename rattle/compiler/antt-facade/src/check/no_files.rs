// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A check whose cache nobody reads can leave no file of any module ([`Project::leave_no_files`]). The cache says so from the
//! start. A file shows what antt checked, so nobody may take such a folder for an empty one, or for that of a check
//! that had no modules.

use std::fs::File;
use std::io::Write;
use std::path::Path;

use crate::check::Leaves;
use crate::project::Project;

/// antt's own files end in `.oantt`. The scripts that read a cache look for this name too.
pub(super) const MARK: &str = "no-module-files";

const SAYS: &str = "\
The step that made this folder was told to leave no files of the modules that it checked, with `--no-module-files`.
So nothing here shows what it checked. If the files are needed, run the step without that option, and with another output.
";

/// Refuses each cache that says so, and marks the check's own before anything is checked.
pub(super) fn begin(project: &Project, own: &Path) -> Result<(), String> {
    let is_marked = |cache: &&Path| cache.join(MARK).symlink_metadata().is_ok();
    let given = project.caches.iter().map(|it| it.as_path());
    let own_too = (!project.leaves_no_files).then_some(own);
    if let Some(cache) = given.chain(own_too).find(is_marked) {
        let cache = cache.display();
        return Err(format!(
            "{cache} has no module files, since its step ran with `--no-module-files`; \
             run that step without it, and with another output"
        ));
    }
    if !project.leaves_no_files {
        return Ok(());
    }

    if matches!(Leaves::of(project), Leaves::Cache) {
        return Err("a check of whole folders is there for its module files, so it can't leave none".to_string());
    }
    let (folder, cannot) = (own.display(), |error| format!("can't use {}: {error}", own.display()));
    std::fs::create_dir_all(own).map_err(cannot)?;
    let mut is_marked = false;
    for entry in std::fs::read_dir(own).map_err(cannot)? {
        let entry = entry.map_err(cannot)?;
        if entry.file_name() != MARK || !entry.file_type().map_err(cannot)?.is_file() {
            return Err(format!("{folder} has files already, so `--no-module-files` can't use it; give another output"));
        }
        is_marked = true;
    }
    if is_marked {
        return Ok(());
    }
    // Only a new file, since a link that comes meanwhile would have this write where it leads.
    let mark = File::create_new(own.join(MARK));
    mark.and_then(|mut it| it.write_all(SAYS.as_bytes())).map_err(cannot)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Module;
    use crate::Term;
    use crate::check::Run;
    use crate::check::report_of;
    use std::sync::mpsc;

    fn path(name: &str) -> crate::Path {
        let mut path = crate::Path::default();
        name.split('.').for_each(|part| path.push(part));
        path
    }

    /// An exported module over a folder whose text is wrong for it until the first attempt has ended. Gives whether each attempt
    /// failed, the theorem, and what the folder of the check has at last.
    fn mended_after_a_refusal(leaves_files: bool) -> (Vec<bool>, Vec<u8>, Vec<String>) {
        let root = std::env::temp_dir().join(format!("antt-facade-{}-mended-{leaves_files}", std::process::id()));
        _ = std::fs::remove_dir_all(&root);
        let (below, cache) = (root.join("below"), root.join("cache"));
        std::fs::create_dir_all(&below).unwrap();
        let file = below.join("Lib.antt");
        std::fs::write(&file, "pub zero : Type 1\nzero = Type 0\n").unwrap();

        let (mut project, mut module) = (Project::default(), Module::default());
        // Enough of them for layers in several columns. If more than one has an error, the whole module is checked again.
        for index in 0..512 {
            let natural = Term::global(path("Prim.Native.Nat"), "ℕ");
            module.define(&format!("n{index}"), natural, Term::global(path("Base"), "zero"), false, index);
        }
        project.add_folder("Base", below.to_str().unwrap());
        project.add_module(&path("Own"), module);
        project.export(&path("Own"));
        if !leaves_files {
            project.leave_no_files();
        }

        let (ended, attempts) = mpsc::channel();
        let own = cache.clone();
        let report = report_of(move |stack| {
            Run::new(project, own, 4, stack)?.to_the_end(|attempt| {
                ended.send(attempt.has_failed()).unwrap();
                std::fs::write(&file, "from Prim.Native.Nat use ℕ\npub zero : ℕ\nzero = 0\n").unwrap();
            })
        });
        assert!(report.is_accepted(), "{:?}", report.error(0));
        let names = cache.read_dir().unwrap().map(|it| it.unwrap().file_name().into_string().unwrap()).collect();
        std::fs::remove_dir_all(root).unwrap();
        (attempts.iter().collect(), report.interface().to_vec(), names)
    }

    /// What a second attempt accepts is checked once more, with files or without, and the theorem is the same.
    #[test]
    fn a_second_attempt_leaves_no_files_either() {
        let (with, theorem, names) = mended_after_a_refusal(true);
        assert!(!theorem.is_empty() && names.contains(&"run-0".to_string()), "{names:?}");
        let (without, same, names) = mended_after_a_refusal(false);
        assert_eq!((&with[..], &without[..]), (&[true, false, false][..], &[true, false, false][..]));
        assert!(theorem == same, "the theorems differ");
        assert_eq!(names, [MARK]);
    }
}
