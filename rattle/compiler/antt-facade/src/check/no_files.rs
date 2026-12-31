// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A check whose cache nobody reads can leave no file of any module ([`Project::leave_no_files`]). The cache says so from the
//! start. A file shows what antt checked, so nobody may take such a folder for an empty one, or for that of a check
//! that had no modules.

use std::path::Path;

use crate::check::Leaves;
use crate::project::Project;

/// antt's own files end in `.oantt`. The scripts that read a cache look for this name too.
const MARK: &str = "no-module-files";

const SAYS: &str = "\
The step that made this folder was told to leave no files of the modules that it checked, with `--no-module-files`.
So nothing here shows what it checked. If the files are needed, empty this folder and run the step without that option.
";

/// Refuses each cache that says so, and marks the check's own before anything is checked.
pub(super) fn begin(project: &Project, own: &Path) -> Result<(), String> {
    let is_marked = |cache: &&Path| cache.join(MARK).symlink_metadata().is_ok();
    let given = project.caches.iter().map(|it| it.as_path());
    let own_too = (!project.leaves_no_files).then_some(own);
    if let Some(cache) = given.chain(own_too).find(is_marked) {
        let cache = cache.display();
        return Err(format!(
            "{cache} has no module files, since its step ran with `--no-module-files`; empty it and run that step without"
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
    for entry in std::fs::read_dir(own).map_err(cannot)? {
        if entry.map_err(cannot)?.file_name() != MARK {
            return Err(format!("{folder} has files already, so a check with `--no-module-files` can't use it; empty it"));
        }
    }
    std::fs::write(own.join(MARK), SAYS).map_err(cannot)
}
