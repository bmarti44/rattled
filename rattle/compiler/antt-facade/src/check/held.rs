// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that holds the library, and runs each step of its host in a copy of itself.
//!
//! **The process that goes on never sees a program.** It has the folders and the interfaces of the crates below, in a project with
//! no crate in it ([`hold`]), and what antt loaded of them ([`check_after_loading`]). A step begins in the copy, on a thread of its
//! own, and all that it reads and makes ends with the copy. What comes back is how it ended, in words ([`tell`]), and from the
//! first step the names of what antt loaded.
//!
//! In a copy the step's first check goes on from what is loaded. If that doesn't fit, and for each further check, it begins from
//! nothing. Where there can be no copy, no step runs here.

use std::cell::RefCell;
use std::io::PipeWriter;
use std::io::Write;
use std::path::PathBuf;
use std::rc::Rc;
use std::sync::Arc;
use std::sync::Mutex;
use std::sync::OnceLock;
use std::sync::PoisonError;
use std::sync::atomic::AtomicBool;
use std::sync::atomic::AtomicUsize;
use std::sync::atomic::Ordering;
use std::sync::mpsc::Receiver;
use std::sync::mpsc::Sender;
use std::sync::mpsc::channel;
use std::thread::Builder;
use std::time::Duration;

use antt_elab::plugin::Plugin;
use antt_elab::session::Job;
use antt_elab::session::Served;
use antt_elab::session::ToLoad;
use antt_elab::session::check_after_loading;
use antt_process_sys::copies::Sleepers;
use antt_process_sys::copies::own_thread;
use antt_process_sys::copies::read_all;
use antt_process_sys::copies::wait_for;
use antt_process_sys::exit_now;
use antt_terms::STACK_BYTES;
use antt_terms::StackBudget;
use antt_text::hash::Sha256;

use crate::check::ABOVE_ALL;
use crate::check::After;
use crate::check::Attempt;
use crate::check::FreedAside;
use crate::check::Leaves;
use crate::check::Run;
use crate::check::finish;
use crate::check::new_folder_in;
use crate::check::options;
use crate::check::prepare_process;
use crate::check::report_of;
use crate::check::resolver;
use crate::interface::Interface;
use crate::library::Library;
use crate::library::Source;
use crate::pieces::Pieces;
use crate::project::DAMAGED;
use crate::project::Project;
use crate::report::Error;
use crate::report::Report;

/// What the host does for one step. It runs in a copy of the process, and says by [`tell`] how it ended.
pub type Step = extern "C" fn();

/// Gives the answer to the last step ([`last`]), or waits for the next. Whether there is to be another step. Both run in the process
/// that goes on, between two copies.
pub type Ask = extern "C" fn() -> bool;

/// How a step ended.
#[derive(Clone)]
pub struct Stepped {
    has_run: bool,
    is_ok: bool,
    said: String,
}

impl Stepped {
    fn not_run(why: impl ToString) -> Stepped {
        Stepped { has_run: false, is_ok: false, said: why.to_string() }
    }

    /// If not, [`Stepped::said`] is why.
    pub fn has_run(&self) -> bool {
        self.has_run
    }

    pub fn is_ok(&self) -> bool {
        self.is_ok
    }

    pub fn said(&self) -> &str {
        &self.said
    }
}

/// In the process that goes on: how the last step ended. In a copy: what its step told.
static LAST: Mutex<Option<Stepped>> = Mutex::new(None);

/// For a step, as the last thing that it does.
pub fn tell(is_ok: bool, said: &str) {
    *lock(&LAST) = Some(Stepped { has_run: true, is_ok, said: said.to_string() });
}

pub fn last() -> Stepped {
    lock(&LAST).clone().unwrap_or_else(|| Stepped::not_run("no step has run"))
}

static FROM_HELD: AtomicUsize = AtomicUsize::new(0);

/// How many steps had a check that went on from what the process holds.
pub fn from_held() -> usize {
    FROM_HELD.load(Ordering::Relaxed)
}

static HELD: Mutex<Option<Shape>> = Mutex::new(None);

/// Holds a project's folders and interfaces, for [`serve`]. It has nothing else.
pub fn hold(library: &mut Project) {
    // A copy can't wait for them.
    let looked = std::mem::take(&mut library.looking_for_damage);
    let was_looked = looked.into_iter().fold(true, |all, it| it.join().is_ok() && all);
    if !was_looked || library.interfaces.iter().any(|(it, _)| it.was_found_damaged()) {
        library.problems.push(DAMAGED.to_string());
    }
    *lock(&HELD) = Some(Shape::of(library));
}

/// How the last step ended, once there is to be no other.
static END: OnceLock<Stepped> = OnceLock::new();

/// Runs steps until the host wants no more, or no copy can be made. Returns how the last one ended.
///
/// The caller's thread and the process's first one sleep meanwhile. Nobody else may live.
pub fn serve(step: Step, answer: Ask, wait: Ask) -> Stepped {
    let Some(shape) = lock(&HELD).take() else {
        return Stepped::not_run("this process holds nothing");
    };
    if let Some(problem) = shape.project.problems.first() {
        return Stepped::not_run(problem);
    }
    prepare_process();
    crate::stacks::end_parsers();

    let mut waiting = vec![own_thread(), std::process::id()];
    waiting.dedup();
    let run = move || {
        let _tells = TellsOfAFault;
        let stepped = match Sleepers::new(&waiting) {
            Ok(sleepers) => Steps { sleepers, step, answer, wait }.serve(shape),
            Err(why) => Stepped::not_run(why),
        };
        end(stepped)
    };
    if let Err(why) = Builder::new().stack_size(STACK_BYTES).spawn(run) {
        return Stepped::not_run(why);
    }
    let end = END.wait().clone();
    _ = std::fs::remove_dir_all(own_folder());
    end
}

/// Between two steps this thread is deep inside of antt, with nothing to go back to. So the caller goes on, and it stays.
fn end(stepped: Stepped) -> ! {
    _ = END.set(stepped);
    stay()
}

fn stay() -> ! {
    loop {
        std::thread::park();
    }
}

/// Nobody waits for a thread that has ended, however it did.
struct TellsOfAFault;

impl Drop for TellsOfAFault {
    fn drop(&mut self) {
        _ = END.set(Stepped::not_run("a fault ended the thread that holds the library"));
    }
}

/// For what antt may write while it loads.
fn own_folder() -> PathBuf {
    std::env::temp_dir().join(format!("rattled-held-{}", std::process::id()))
}

/// What is loaded before a crate is known: the folders, and the libraries that come from interfaces.
struct Shape {
    project: Project,
    interfaces: Vec<Arc<Interface>>,
}

impl Shape {
    fn of(project: &Project) -> Shape {
        let mut shape = project.folders_alone();
        shape.axioms.clear();
        let below = project.libraries.iter().filter(|it| !it.at_hand());
        shape.libraries.extend(below.map(|it| Library::new(&it.name, Source::Interface)));
        let empty = Source::Pieces(Pieces::passing_on(Vec::new()));
        shape.libraries.push(Library::new(ABOVE_ALL, empty));
        let interfaces = project.interfaces.iter().map(|it| it.0.clone()).collect();
        Shape { project: shape, interfaces }
    }

    /// antt compares the interfaces and the options. It doesn't know what the caller has hashed.
    fn serves(&self, project: &Project) -> bool {
        self.project.hashed.intact().is_ok()
            && self.project.folders == project.folders
            && self.project.caches == project.caches
            && self.project.hashed.is_as(&project.hashed)
            && project.axioms.is_empty()
    }
}

/// How a step begins.
#[derive(Clone, Default)]
struct Start {
    /// Whether its first check goes on from what is loaded, after these attempts.
    from_held: bool,
    earlier: Vec<After>,
    /// Whether it says what antt loaded.
    tells_what_came: bool,
}

struct Steps {
    sleepers: Sleepers,
    step: Step,
    answer: Ask,
    wait: Ask,
}

enum Went {
    /// This is the copy, in which the step has begun.
    Here(InACopy),
    There(Stepped, Option<ToLoad>),
}

impl Steps {
    /// The thread that copies the process.
    fn serve(self, shape: Shape) -> Stepped {
        let steps = Rc::new(self);
        let mut start = Start { tells_what_came: true, ..Start::default() };
        let mut shape = Some(shape);
        loop {
            let (stepped, came) = match steps.one(start.clone()) {
                Went::Here(copy) => copy.answers_from_nothing(),
                Went::There(stepped, came) => (stepped, came),
            };
            if !steps.answers(&stepped) {
                return stepped;
            }
            if let Some(came) = came
                && let Some(shape) = shape.take()
            {
                // It comes back only if that can't be loaded.
                let why = steps.clone().serve_from_what_is_held(shape, came);
                note(&format!("each check begins from nothing: {why}"));
                start.tells_what_came = false;
            }
            if !(steps.wait)() {
                return stepped;
            }
        }
    }

    fn answers(&self, stepped: &Stepped) -> bool {
        *lock(&LAST) = Some(stepped.clone());
        stepped.has_run && (self.answer)()
    }

    fn serve_from_what_is_held(self: Rc<Self>, mut shape: Shape, came: ToLoad) -> String {
        let folder = match new_folder_in(&own_folder()) {
            Ok(it) => it,
            Err(why) => return why.to_string(),
        };
        let stack = StackBudget::at_thread_entry(STACK_BYTES);
        let below = std::mem::take(&mut shape.interfaces).into_iter();
        let options = options(&shape.project, below, &Leaves::Interface(String::new()), folder, 1, stack);
        let (_libraries, mut resolver) = match resolver(&mut shape.project) {
            Ok(it) => it,
            Err(why) => return why,
        };

        let in_hand = Rc::new(RefCell::new(None));
        let theirs = in_hand.clone();
        let next = move || {
            let copy = self.next_copy();
            let (job, run, attempt) = copy.first_job(&shape, stack);
            *theirs.borrow_mut() = Some((copy, run, attempt));
            job
        };
        let served = check_after_loading(came, &mut resolver, options, Box::new(next));

        // Only a copy that has a job in hand comes this far with one.
        let Some((copy, run, attempt)) = in_hand.borrow_mut().take() else {
            return match served {
                Ok(Served::OnItsOwn(why)) => why,
                Ok(Served::Checked(_)) => "antt never asked for a job".to_string(),
                Err(why) => why.to_string(),
            };
        };
        copy.ends_first_job(run, attempt, served)
    }

    /// Returns in a copy. Here it answers each step, and waits for the next.
    fn next_copy(&self) -> InACopy {
        let mut stepped = last();
        while (self.wait)() {
            match self.one(Start { from_held: true, ..Start::default() }) {
                Went::Here(copy) => return copy,
                Went::There(it, _) => stepped = it,
            }
            if !self.answers(&stepped) {
                break;
            }
        }
        end(stepped)
    }

    /// Runs one step, if need be once more from another start.
    fn one(&self, mut start: Start) -> Went {
        loop {
            crate::trial_mark("asked for");
            let said = match self.copied() {
                Err(why) => {
                    let why = format!("it can't copy itself: {why}");
                    return Went::There(Stepped::not_run(why), None);
                }
                Ok(Copied::Here(to)) => return Went::Here(InACopy::begin(self.step, start, to)),
                Ok(Copied::There(said)) => said,
            };
            let why = match said {
                Some(Said::Ended(stepped, was_from_held, came)) => {
                    FROM_HELD.fetch_add(usize::from(was_from_held), Ordering::Relaxed);
                    return Went::There(stepped, came);
                }
                Some(Said::Again(after)) if start.earlier.len() < 3 => {
                    start.earlier.push(after);
                    continue;
                }
                Some(Said::OnItsOwn(why)) => why,
                _ => "its copy of the process that holds the library broke off".to_string(),
            };
            if !start.from_held {
                return Went::There(Stepped::not_run(why), None);
            }
            note(&format!("this step begins again from nothing: {why}"));
            start = Start::default();
        }
    }

    fn copied(&self) -> std::io::Result<Copied> {
        let (mut from, to) = std::io::pipe()?;
        let Some(copy) = self.sleepers.copy()? else {
            drop(from);
            return Ok(Copied::Here(to));
        };
        drop(to);
        let bytes = read_all(&mut from, copy, STUCK_AFTER);
        crate::trial_mark("the copy's answer is here");
        let ended_well = wait_for(copy);
        crate::trial_mark("the copy has ended");
        Ok(Copied::There(bytes.ok().filter(|_| ended_well).and_then(|it| Said::read(&it))))
    }
}

fn note(what: &str) {
    // Nobody is left to tell if this fails.
    _ = writeln!(std::io::stderr(), "note: {what}");
}

/// How long a copy may use no processor time.
const STUCK_AFTER: Duration = Duration::from_secs(30);

enum Copied {
    /// This is the copy, which is to send how its step ended.
    Here(PipeWriter),
    /// What the copy sent. `None`: it broke off.
    There(Option<Said>),
}

/// Whether this process is a copy, which ends without tidying up.
static ENDS_SOON: AtomicBool = AtomicBool::new(false);

pub(crate) fn ends_soon() -> bool {
    ENDS_SOON.load(Ordering::Relaxed)
}

/// A crate's project, its cache, and how many threads it may use.
type Question = (Project, PathBuf, usize);

/// To the thread that has the library, with where the answer goes. Only a copy has one.
static ASKS: Mutex<Option<Sender<(Question, Sender<Report>)>>> = Mutex::new(None);

/// Gives the question back if this process isn't a copy.
pub(super) fn check(question: Question) -> Result<Report, Question> {
    let Some(asks) = lock(&ASKS).clone() else {
        return Err(question);
    };
    let (answers, answer) = channel();
    let lost = "the thread that has the library ended";
    asks.send((question, answers)).map_err(|it| it.0.0)?;
    Ok(answer.recv().unwrap_or_else(|_| Report(Err(vec![Error::without_location(lost.to_string())]))))
}

fn is_a_crates(project: &Project) -> bool {
    let asks_more = !project.computed.is_empty() || !project.described.is_empty() || !project.whole.is_empty();
    !asks_more && matches!(Leaves::of(project), Leaves::Interface(_))
}

/// The thread of a copy that has the library. The step runs on another.
struct InACopy {
    start: Start,
    questions: Receiver<(Question, Sender<Report>)>,
    outcome: Arc<Outcome>,
    /// Where the answer to the first job goes.
    asker: RefCell<Option<Sender<Report>>>,
}

/// What the copy sends in the end.
struct Outcome {
    to: Mutex<Option<PipeWriter>>,
    was_from_held: AtomicBool,
    came: Mutex<Option<ToLoad>>,
}

impl Outcome {
    /// The process ends here. If something goes wrong, the other one sees no whole message.
    fn send(&self, said: Said) -> ! {
        let Some(mut to) = lock(&self.to).take() else {
            // The other thread is about to end the process.
            stay()
        };
        let was_sent = to.write_all(&said.into_bytes()).is_ok();
        drop(to);
        exit_now(u8::from(!was_sent))
    }
}

impl InACopy {
    fn begin(step: Step, start: Start, to: PipeWriter) -> InACopy {
        crate::trial_mark("copy: begins");
        ENDS_SOON.store(true, Ordering::Relaxed);
        crate::stacks::watch_from_beside();
        *lock(&LAST) = None;
        let (asks, questions) = channel();
        *lock(&ASKS) = Some(asks);
        let outcome = Arc::new(Outcome {
            to: Mutex::new(Some(to)),
            was_from_held: AtomicBool::new(false),
            came: Mutex::new(None),
        });
        let theirs = outcome.clone();
        let run = move || {
            step();
            crate::trial_mark("copy: its step has ended");
            let Some(stepped) = lock(&LAST).take() else {
                // A step that says nothing counts as one that broke off.
                exit_now(1)
            };
            let came = lock(&theirs.came).take();
            theirs.send(Said::Ended(stepped, theirs.was_from_held.load(Ordering::Relaxed), came))
        };
        if Builder::new().spawn(run).is_err() {
            exit_now(1);
        }
        InACopy { start, questions, outcome, asker: RefCell::new(None) }
    }

    fn next(&self) -> (Question, Sender<Report>) {
        // The step's thread ends the process, and never only itself.
        self.questions.recv().unwrap_or_else(|_| stay())
    }

    /// Until the step has ended.
    fn answers_from_nothing(&self) -> ! {
        loop {
            let (question, asker) = self.next();
            _ = asker.send(self.answer_from_nothing(question));
        }
    }

    fn answer_from_nothing(&self, (project, cache, threads): Question) -> Report {
        let tells = self.start.tells_what_came && is_a_crates(&project);
        let outcome = self.outcome.clone();
        report_of(move |stack| {
            let mut run = Run::new(project, cache, threads, stack)?;
            run.tells_what_came = tells;
            run.to_the_end(|attempt| {
                if tells {
                    let checked = attempt.checked.0.as_mut();
                    *lock(&outcome.came) = checked.and_then(|it| it.came.take());
                }
            })
        })
    }

    /// What the step wants checked first, if what is loaded serves it.
    fn first_job(&self, shape: &Shape, stack: StackBudget) -> (Job, Run, Attempt) {
        let (question, asker) = self.next();
        if !self.start.from_held || !is_a_crates(&question.0) || !shape.serves(&question.0) {
            _ = asker.send(self.answer_from_nothing(question));
            self.answers_from_nothing();
        }
        let (project, cache, threads) = question;
        let begun = Run::new(project, cache, threads, stack).and_then(|mut run| {
            self.start.earlier.iter().try_for_each(|it| run.goes_on(*it))?;
            let begun = run.begin()?;
            Ok((run, begun))
        });
        match begun {
            Ok((run, begun)) => {
                *self.asker.borrow_mut() = Some(asker);
                let job = Job { roots: begun.roots, options: begun.options, resolver: begun.resolver };
                (job, run, begun.attempt)
            }
            Err(errors) => {
                _ = asker.send(Report(Err(errors)));
                self.answers_from_nothing()
            }
        }
    }

    fn ends_first_job<E: ToString>(&self, mut run: Run, mut attempt: Attempt, served: Result<Served, E>) -> ! {
        let found = match served {
            Ok(Served::OnItsOwn(why)) => self.outcome.send(Said::OnItsOwn(why)),
            Err(refused) => Err(vec![Error::without_location(refused.to_string())]),
            Ok(Served::Checked(checked)) => {
                attempt.checked = FreedAside(Some(*checked));
                let ended = run.noted(attempt);
                match run.intact().and(ended) {
                    Err(errors) => Err(errors),
                    Ok(attempt) => match run.after(&attempt) {
                        Some(after) => self.outcome.send(Said::Again(after)),
                        None => finish(run, attempt),
                    },
                }
            }
        };
        self.outcome.was_from_held.store(true, Ordering::Relaxed);
        if let Some(asker) = self.asker.borrow_mut().take() {
            _ = asker.send(Report(found));
        }
        self.answers_from_nothing()
    }
}

/// What a copy sends: a hash of the rest, and then that.
enum Said {
    /// How the step ended, whether it had a check that went on from what is loaded, and what antt loaded.
    Ended(Stepped, bool, Option<ToLoad>),
    /// Another attempt is due, in a copy that begins like this one.
    Again(After),
    OnItsOwn(String),
}

const HASH_LENGTH: usize = 32;

impl Said {
    fn into_bytes(self) -> Vec<u8> {
        let mut bytes = vec![0; HASH_LENGTH];
        let into = &mut bytes;
        match self {
            Said::Ended(stepped, was_from_held, came) => {
                into.extend([0, u8::from(stepped.is_ok), u8::from(was_from_held), u8::from(came.is_some())]);
                put(into, stepped.said.as_bytes());
                let came = came.unwrap_or_default();
                put_all(into, &came.modules);
                put_all(into, &came.opened);
                put_all(into, &Vec::from_iter(came.items.iter().map(|it| it.0.clone())));
                put_all(into, &Vec::from_iter(came.items.iter().map(|it| it.1.clone())));
                put_all(into, &came.bodies);
            }
            Said::Again(after) => into.extend([1, after as u8]),
            Said::OnItsOwn(why) => {
                into.push(2);
                put(into, why.as_bytes());
            }
        }
        let hash = Sha256::digest(&bytes[HASH_LENGTH..]).0;
        bytes[..HASH_LENGTH].copy_from_slice(&hash);
        bytes
    }

    fn read(bytes: &[u8]) -> Option<Said> {
        let (hash, rest) = bytes.split_at_checked(HASH_LENGTH)?;
        if Sha256::digest(rest).0 != *hash {
            return None;
        }
        let (kind, mut rest) = rest.split_first()?;
        let from = &mut rest;
        let said = match kind {
            0 => {
                let [is_ok, was_from_held, has_come] = *from.split_off(..3)?.first_chunk()?;
                let said = String::from_utf8(take(from)?.to_vec()).ok()?;
                let (modules, opened) = (take_all(from)?, take_all(from)?);
                let items = take_all(from)?.into_iter().zip(take_all(from)?).collect();
                let came = ToLoad { modules, opened, items, bodies: take_all(from)? };
                let stepped = Stepped { has_run: true, is_ok: is_ok == 1, said };
                Said::Ended(stepped, was_from_held == 1, (has_come == 1).then_some(came))
            }
            1 => {
                let after = from.split_off_first()?;
                let all = [After::ErrorsInLayers, After::ErrorsWithFewMounts, After::AcceptedOverFiles];
                Said::Again(all.into_iter().find(|it| *it as u8 == *after)?)
            }
            2 => Said::OnItsOwn(String::from_utf8(take(from)?.to_vec()).ok()?),
            _ => return None,
        };
        rest.is_empty().then_some(said)
    }
}

fn put(into: &mut Vec<u8>, bytes: &[u8]) {
    into.extend((bytes.len() as u64).to_le_bytes());
    into.extend(bytes);
}

fn take_number(from: &mut &[u8]) -> Option<usize> {
    usize::try_from(u64::from_le_bytes(*from.split_off(..8)?.first_chunk()?)).ok()
}

fn take<'a>(from: &mut &'a [u8]) -> Option<&'a [u8]> {
    let length = take_number(from)?;
    from.split_off(..length)
}

fn put_all(into: &mut Vec<u8>, all: &[String]) {
    into.extend((all.len() as u64).to_le_bytes());
    all.iter().for_each(|it| put(into, it.as_bytes()));
}

fn take_all(from: &mut &[u8]) -> Option<Vec<String>> {
    let count = take_number(from)?;
    (0..count).map(|_| String::from_utf8(take(from)?.to_vec()).ok()).collect()
}

fn lock<T>(it: &Mutex<T>) -> std::sync::MutexGuard<'_, T> {
    it.lock().unwrap_or_else(PoisonError::into_inner)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// What [`Outcome::send`] writes, and then what [`Said::read`] makes of it after `harm`.
    fn read_after(harm: impl FnOnce(&mut Vec<u8>)) -> Option<Said> {
        let stepped = Stepped { has_run: true, is_ok: true, said: "how it ended".to_string() };
        let mut bytes = Said::Ended(stepped, true, None).into_bytes();
        harm(&mut bytes);
        Said::read(&bytes)
    }

    #[test]
    fn a_report_is_read_whole_or_not_at_all() {
        let whole = read_after(|_| {});
        assert!(matches!(whole, Some(Said::Ended(it, true, None)) if it.is_ok && it.said == "how it ended"));
        let mut length = 0;
        read_after(|it| length = it.len());
        for at in 0..length {
            assert!(read_after(|it| it.truncate(at)).is_none(), "{at}");
            assert!(read_after(|it| it[at] ^= 1).is_none(), "{at}");
        }
        assert!(read_after(|it| it.push(0)).is_none());
    }
}
