// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that loads the library, waits, runs one step and ends. Its caller starts the next one for the next step.
//!
//! It makes no copy of itself, so it is the same on each system. What one step leaves to the next is a list of names, of what antt
//! loaded, in a file beside the output. That is only a hint.

use std::path::PathBuf;
use std::sync::OnceLock;
use std::sync::atomic::AtomicBool;
use std::sync::atomic::Ordering;
use std::thread::Builder;

use antt_elab::session::ToLoad;
use antt_elab::session::check_after_loading;
use antt_process_sys::exit_now;
use antt_terms::STACK_BYTES;
use antt_terms::StackBudget;

use super::END;
use super::Host;
use super::InACopy;
use super::LAST;
use super::STEP_FOLDER;
use super::Said;
use super::Shape;
use super::Start;
use super::Stepped;
use super::TellsOfAFault;
use super::folders::Folders;
use super::key::Key;
use super::lock;
use crate::check::Leaves;
use crate::check::options;
use crate::check::resolver;

pub(super) static WAITING: OnceLock<Waiting> = OnceLock::new();

pub(super) struct Waiting {
    key: Key,
    folders: Folders,
    host: Host,
    /// The list of names.
    hint: PathBuf,
    has_waited: AtomicBool,
}

impl Waiting {
    pub(super) fn new(key: Key, folders: Folders, host: Host, output: &str) -> Waiting {
        let folders = folders.that_last();
        Waiting { key, folders, host, hint: format!("{output}.loads").into(), has_waited: AtomicBool::new(false) }
    }

    pub(super) fn has_waited(&self) -> bool {
        self.has_waited.load(Ordering::Acquire)
    }

    /// The step's thread, before it reads anything of its crate.
    pub(super) fn waits(&self) {
        if self.has_waited() {
            return;
        }
        crate::trial_mark("waits: the step could begin");
        if !(self.host.wait)() {
            self.folders.clone().remove();
            exit_now(0);
        }
        crate::trial_mark("a question came");
        if !(self.host.make_room)() {
            self.refuses("an old result is in the way");
        }
        crate::trial_mark("asked for");
        let Some(folder) = STEP_FOLDER.get() else {
            self.refuses("it has no folder");
        };
        if let Err(why) = self.folders.clear().and_then(|()| self.folders.begin(folder)) {
            self.refuses(&format!("can't begin a step in {}: {why}", folder.display()));
        }
        crate::trial_mark("waits: has antt's files");
        self.has_waited.store(true, Ordering::Release);
    }

    fn refuses(&self, why: &str) -> ! {
        eprintln!("error: no answer to this step: {why}");
        self.folders.clone().remove();
        exit_now(1)
    }

    /// The process ends here. It answers once all files are in their place, and then only tidies up.
    pub(super) fn ends(&self, stepped: Stepped, was_from_held: bool, came: Option<ToLoad>) -> ! {
        if !stepped.has_run {
            self.refuses(&stepped.said);
        }
        if !self.has_waited() {
            self.refuses(super::NO_WAIT);
        }
        if let Err(why) = self.key.look() {
            self.refuses(&why);
        }
        crate::trial_mark("looked at the library again");
        let folder = STEP_FOLDER.get().filter(|_| stepped.is_ok);
        if let Some(Err(why)) = folder.map(|it| self.folders.put_in_place(it)) {
            self.refuses(&format!("can't put the step's result in its place: {why}"));
        }
        crate::trial_mark("the result is in its place");
        if crate::trial_is_set("TRIAL_PHASES") {
            eprintln!("from what is held: {was_from_held}");
        }
        *lock(&LAST) = Some(stepped.clone());
        let was_answered = (self.host.answer)();
        if let Some(came) = came {
            let said = Said { stepped, was_from_held, came: Some(came), pages: Vec::new() };
            // (in a folder of its own first, since the next process may read it now, or write its own)
            let new = self.folders.for_hint();
            _ = std::fs::write(&new, said.into_bytes()).and_then(|()| std::fs::rename(&new, &self.hint));
        }
        self.folders.clone().remove();
        exit_now(u8::from(!was_answered))
    }

    fn hint(&self) -> Option<ToLoad> {
        Said::read(&std::fs::read(&self.hint).ok()?)?.came
    }
}

/// It returns only if there is no step.
pub(super) fn serve(shape: Shape, waiting: Waiting) -> Stepped {
    let made = waiting.folders.for_step(1).and_then(|step| Ok((step, waiting.folders.for_loading()?)));
    let (step, loading) = match made {
        Ok(it) => it,
        Err(why) => return Stepped::not_run(why),
    };
    if STEP_FOLDER.set(step).is_err() || WAITING.set(waiting).is_err() {
        return Stepped::not_run("this process has served already");
    }
    let run = move || {
        let _tells = TellsOfAFault;
        super::end(Stepped::not_run(runs(shape, loading)))
    };
    match Builder::new().stack_size(STACK_BYTES).spawn(run) {
        Ok(_) => END.wait().clone(),
        Err(why) => Stepped::not_run(why),
    }
}

fn runs(mut shape: Shape, loading: PathBuf) -> String {
    let Some(waiting) = WAITING.get() else {
        return "nobody waits".to_string();
    };
    crate::stacks::watch_from_beside();
    let hint = waiting.hint();
    let start = Start { from_held: hint.is_some(), tells: hint.is_none() };
    // The step prepares what doesn't depend on its crate, while the library is loaded here.
    let own = InACopy::begin(waiting.host, start, None);
    let Some(hint) = hint else {
        own.answers_from_nothing()
    };

    let threads = std::env::var("TRIAL_LOAD_THREADS").ok().and_then(|it| it.parse().ok()).unwrap_or(1);
    let stack = StackBudget::at_thread_entry(STACK_BYTES);
    let below = std::mem::take(&mut shape.interfaces).into_iter();
    let options = options(&shape.project, below, &Leaves::Interface(String::new()), loading, threads, stack);
    let (_libraries, mut resolver) = match resolver(&mut shape.project) {
        Ok(it) => it,
        Err(why) => return why,
    };
    let own = std::rc::Rc::new((own, std::cell::RefCell::new(None)));
    let theirs = own.clone();
    let next = move || {
        crate::trial_mark("waits: the library is loaded");
        let (job, run, attempt) = theirs.0.first_job(&shape, stack);
        *theirs.1.borrow_mut() = Some((run, attempt));
        job
    };
    let served = check_after_loading(hint, &mut resolver, options, Box::new(next));
    let Some((run, attempt)) = own.1.borrow_mut().take() else {
        return match served {
            Ok(super::Served::OnItsOwn(why)) => why,
            Ok(super::Served::Checked(_)) => "antt never asked for a job".to_string(),
            Err(why) => why.to_string(),
        };
    };
    own.0.ends_first_job(run, attempt, served)
}
