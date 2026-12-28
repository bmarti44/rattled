// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that holds what the checks of its crates load of the crates below and of the folders.
//!
//! The first check runs in a copy of the process, from nothing, and says what it loaded. Then a thread loads that, for a
//! project with no crate in it ([`check_after_loading`]). For each further check that thread copies the process. The copy goes on
//! with the crate's own project, writes what it found into a pipe, and ends. So no check meets what another one made.
//!
//! In doubt a check isn't answered from what is held. It then runs in a copy that begins from nothing, and if there can be no copy
//! either, in this process as always.

use std::cell::RefCell;
use std::io::PipeWriter;
use std::io::Write;
use std::path::PathBuf;
use std::rc::Rc;
use std::sync::Arc;
use std::sync::Mutex;
use std::sync::PoisonError;
use std::sync::atomic::AtomicBool;
use std::sync::atomic::AtomicUsize;
use std::sync::atomic::Ordering;
use std::thread::Builder;
use std::time::Duration;

use antt_elab::plugin::Plugin;
use antt_elab::session::Job;
use antt_elab::session::Served;
use antt_elab::session::ToLoad;
use antt_elab::session::check_after_loading;
use antt_process_sys::desk::Desk;
use antt_process_sys::desk::read_all;
use antt_process_sys::desk::wait_for;
use antt_process_sys::desk::where_the_first_thread_sleeps;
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
use crate::report::Accepted;
use crate::report::Error;
use crate::report::Report;

/// A crate's project, its cache, and how many threads it may use.
type Question = (Project, PathBuf, usize);

/// The question comes back if there can be no copy.
type Answer = Result<Report, Question>;

type OurDesk = Desk<Question, Answer>;

/// `None`: this process holds nothing.
static HELD: Mutex<Option<Held>> = Mutex::new(None);

#[derive(Default)]
struct Held {
    desk: Option<Arc<OurDesk>>,
    interfaces: Vec<Arc<Interface>>,
    /// Where the process's first thread sleeps, if that isn't the one that asks.
    first: Option<String>,
}

/// Whether this process is a copy, which ends without tidying up.
static ENDS_SOON: AtomicBool = AtomicBool::new(false);

pub(crate) fn ends_soon() -> bool {
    ENDS_SOON.load(Ordering::Relaxed)
}

static BY_COPIES: AtomicUsize = AtomicUsize::new(0);
static FROM_HELD: AtomicUsize = AtomicUsize::new(0);

/// How many checks a copy of this process has answered, and how many of these from what the process holds.
pub fn answered() -> (usize, usize) {
    (BY_COPIES.load(Ordering::Relaxed), FROM_HELD.load(Ordering::Relaxed))
}

/// From now on this process holds what its checks load. Whether it can.
///
/// The thread that calls this is the one that asks for checks. If it isn't the process's first one, that one only waits for it to
/// end.
pub fn hold() -> bool {
    match where_the_first_thread_sleeps() {
        Ok(first) => {
            lock(&HELD).get_or_insert_default().first = first;
            true
        }
        Err(why) => {
            tell(&format!("this process can't hold what its checks load: {why}"));
            false
        }
    }
}

/// The same interface as it was given before, if this process holds that. A hash of all its bytes tells.
pub(crate) fn as_held(interface: Interface) -> (Arc<Interface>, bool) {
    let mut held = lock(&HELD);
    let Some(held) = &mut *held else {
        return (Arc::new(interface), false);
    };
    if let Some(it) = held.interfaces.iter().find(|it| it.is_the_same(&interface)) {
        return (it.clone(), true);
    }
    let interface = Arc::new(interface);
    held.interfaces.push(interface.clone());
    (interface, false)
}

/// Gives the question back if this process holds nothing, or the project isn't one of a crate alone.
pub(super) fn check(mut project: Project, cache: PathBuf, threads: usize) -> Result<Report, (Project, PathBuf)> {
    let Some(desk) = lock(&HELD).as_mut().filter(|_| is_a_crates(&project)).and_then(Held::desk) else {
        return Err((project, cache));
    };
    crate::stacks::end_parsers();
    // A copy can't wait for them.
    let looked = std::mem::take(&mut project.looking_for_damage);
    if !looked.into_iter().fold(true, |all, it| it.join().is_ok() && all) {
        project.problems.push(DAMAGED.to_string());
    }
    let (project, cache, _) = match desk.ask((project, cache, threads)) {
        Ok(Ok(report)) => return Ok(report),
        Ok(Err(question)) | Err(Some(question)) => question,
        Err(None) => {
            let message = "the process that holds the library lost a check; start it again".to_string();
            return Ok(Report(Err(vec![Error::without_location(message)])));
        }
    };
    Err((project, cache))
}

fn is_a_crates(project: &Project) -> bool {
    let asks_more = !project.computed.is_empty() || !project.described.is_empty() || !project.whole.is_empty();
    !asks_more && matches!(Leaves::of(project), Leaves::Interface(_))
}

impl Held {
    fn desk(&mut self) -> Option<Arc<OurDesk>> {
        if self.desk.is_none() {
            prepare_process();
            let desk = Arc::new(Desk::new(self.first.clone()));
            let theirs = Closes(desk.clone());
            let run = move || answer_all(&theirs.0, StackBudget::at_thread_entry(STACK_BYTES));
            Builder::new().stack_size(STACK_BYTES).spawn(run).ok()?;
            self.desk = Some(desk);
        }
        self.desk.clone()
    }
}

/// Nobody waits for a thread that has ended, however it did.
struct Closes(Arc<OurDesk>);

impl Drop for Closes {
    fn drop(&mut self) {
        self.0.close();
    }
}

/// The thread that copies the process.
fn answer_all(desk: &Arc<OurDesk>, stack: StackBudget) {
    let question = desk.next();
    let held = Shape::of(&question.0);
    let to_load = answer_from_nothing(desk, question);
    if let Some(to_load) = to_load {
        // It comes back if it can't load, or can't go on.
        _ = answer_from_what_is_held(desk, held, to_load, stack);
    }
    loop {
        let question = desk.next();
        answer_from_nothing(desk, question);
    }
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

/// What a copy is in the middle of.
struct InHand {
    run: Run,
    attempt: Attempt,
    to: PipeWriter,
}

fn answer_from_what_is_held(
    desk: &Arc<OurDesk>,
    mut shape: Shape,
    to_load: ToLoad,
    stack: StackBudget,
) -> Result<(), String> {
    let folder = new_folder_in(&std::env::temp_dir().join(format!("rattled-held-{}", std::process::id())));
    let folder = folder.map_err(|it| it.to_string())?;
    let below = std::mem::take(&mut shape.interfaces).into_iter();
    let options = options(&shape.project, below, &Leaves::Interface(String::new()), folder, 1, stack);
    let (_libraries, mut resolver) = resolver(&mut shape.project)?;

    let in_hand = Rc::new(RefCell::new(None));
    let (theirs, desk) = (in_hand.clone(), desk.clone());
    let next = move || {
        loop {
            let question = desk.next();
            if !shape.serves(&question.0) {
                answer_from_nothing(&desk, question);
                continue;
            }
            if let Some((job, it)) = answer_next(&desk, question, stack) {
                *theirs.borrow_mut() = Some(it);
                return job;
            }
        }
    };
    let served = check_after_loading(to_load, &mut resolver, options, Box::new(next));

    // Only a copy that has a job in hand comes this far with one.
    let Some(InHand { run, mut attempt, to }) = in_hand.borrow_mut().take() else {
        return served.map(|_| ()).map_err(|it| it.to_string());
    };
    let said = match served {
        Ok(Served::OnItsOwn(why)) => Said::OnItsOwn(why),
        Ok(Served::Checked(checked)) => {
            attempt.checked = FreedAside(Some(*checked));
            said_of(run, attempt)
        }
        Err(refused) => Said::Found(Err(vec![Error::without_location(refused.to_string())])),
    };
    said.send(to)
}

fn said_of(mut run: Run, attempt: Attempt) -> Said {
    let ended = run.noted(attempt);
    let ended = run.intact().and(ended);
    let attempt = match ended {
        Ok(attempt) => attempt,
        Err(errors) => return Said::Found(Err(errors)),
    };
    match run.after(&attempt) {
        Some(after) => Said::Again(after),
        None => Said::Found(finish(run, attempt)),
    }
}

/// Returns in a copy, with its job. In this process it has given the answer.
fn answer_next(desk: &OurDesk, question: Question, stack: StackBudget) -> Option<(Job, InHand)> {
    let mut earlier = Vec::new();
    loop {
        let said = match copied(desk) {
            Err(why) => {
                no_copy(&why);
                desk.answer(Err(question));
                return None;
            }
            Ok(Copied::Here(to)) => {
                let (project, cache, threads) = question;
                return Some(begin(project, cache, threads, stack, &earlier, to));
            }
            Ok(Copied::There(said)) => said,
        };
        match said {
            Some(Said::Found(found)) => {
                BY_COPIES.fetch_add(1, Ordering::Relaxed);
                FROM_HELD.fetch_add(1, Ordering::Relaxed);
                desk.answer(Ok(Report(found)));
                return None;
            }
            // The project is here as it was, so another copy goes on from it.
            Some(Said::Again(after)) if earlier.len() < 3 => earlier.push(after),
            said => {
                let why = match said {
                    Some(Said::OnItsOwn(why)) => why,
                    _ => "its copy of the process that holds the library broke off".to_string(),
                };
                tell(&format!("this check begins again from nothing: {why}"));
                answer_from_nothing(desk, question);
                return None;
            }
        }
    }
}

fn no_copy(why: &std::io::Error) {
    tell(&format!("this check can't use what the process holds, since that can't copy itself: {why}"));
}

fn tell(what: &str) {
    // Nobody is left to tell if this fails.
    _ = writeln!(std::io::stderr(), "note: {what}");
}

/// In a copy.
fn begin(
    project: Project,
    cache: PathBuf,
    threads: usize,
    stack: StackBudget,
    earlier: &[After],
    to: PipeWriter,
) -> (Job, InHand) {
    crate::stacks::watch_from_beside();
    let begun = Run::new(project, cache, threads, stack).and_then(|mut run| {
        earlier.iter().try_for_each(|it| run.goes_on(*it))?;
        let begun = run.begin()?;
        Ok((run, begun))
    });
    match begun {
        Ok((run, begun)) => {
            let job = Job { roots: begun.roots, options: begun.options, resolver: begun.resolver };
            (job, InHand { run, attempt: begun.attempt, to })
        }
        Err(errors) => Said::Found(Err(errors)).send(to),
    }
}

/// Gives the answer, and what the check loaded.
fn answer_from_nothing(desk: &OurDesk, question: Question) -> Option<ToLoad> {
    let (to, question) = match copied(desk) {
        Ok(Copied::Here(to)) => (to, question),
        Ok(Copied::There(Some(Said::FromNothing(found, came)))) => {
            BY_COPIES.fetch_add(1, Ordering::Relaxed);
            desk.answer(Ok(Report(found)));
            return came;
        }
        Ok(Copied::There(_)) => {
            tell("a copy of this process broke off, so this check runs in the process itself");
            desk.answer(Err(question));
            return None;
        }
        Err(why) => {
            no_copy(&why);
            desk.answer(Err(question));
            return None;
        }
    };

    let (project, cache, threads) = question;
    let came = Arc::new(Mutex::new(None));
    let theirs = came.clone();
    let report = report_of(move |stack| {
        let mut run = Run::new(project, cache, threads, stack)?;
        run.tells_what_came = true;
        run.to_the_end(|attempt| {
            let checked = attempt.checked.0.as_mut();
            *lock(&theirs) = checked.and_then(|it| it.came.take());
        })
    });
    let came = lock(&came).take();
    Said::FromNothing(report.0, came).send(to)
}

/// How long a copy may use no processor time.
const STUCK_AFTER: Duration = Duration::from_secs(30);

enum Copied {
    /// This is the copy, which is to send what it finds.
    Here(PipeWriter),
    /// What the copy sent. `None`: it broke off.
    There(Option<Said>),
}

fn copied(desk: &OurDesk) -> std::io::Result<Copied> {
    let (mut from, to) = std::io::pipe()?;
    let Some(copy) = desk.copy()? else {
        drop(from);
        crate::trial_mark("copy: begins");
        ENDS_SOON.store(true, Ordering::Relaxed);
        return Ok(Copied::Here(to));
    };
    drop(to);
    let bytes = read_all(&mut from, copy, STUCK_AFTER);
    crate::trial_mark("the copy's answer is here");
    let ended_well = wait_for(copy);
    crate::trial_mark("the copy has ended");
    Ok(Copied::There(bytes.ok().filter(|_| ended_well).and_then(|it| Said::read(&it))))
}

/// What a copy sends: a hash of the rest, and then that.
enum Said {
    Found(Result<Accepted, Vec<Error>>),
    /// The same of a check that began from nothing, and what it loaded.
    FromNothing(Result<Accepted, Vec<Error>>, Option<ToLoad>),
    /// Another attempt is due, which begins like this one.
    Again(After),
    OnItsOwn(String),
}

const HASH_LENGTH: usize = 32;

impl Said {
    /// The process ends here. If something goes wrong, the other one sees no whole message.
    fn send(self, mut to: PipeWriter) -> ! {
        crate::trial_mark("copy: has found it");
        let was_sent = to.write_all(&self.into_bytes()).is_ok();
        drop(to);
        exit_now(u8::from(!was_sent))
    }

    fn into_bytes(self) -> Vec<u8> {
        let mut bytes = vec![0; HASH_LENGTH];
        let into = &mut bytes;
        match self {
            Said::Found(found) => {
                into.push(0);
                put_found(into, found);
            }
            Said::FromNothing(found, came) => {
                into.push(1);
                put_found(into, found);
                put_number(into, usize::from(came.is_some()));
                let came = came.unwrap_or_default();
                put_all(into, &came.modules);
                put_all(into, &came.opened);
                put_all(into, &Vec::from_iter(came.items.iter().map(|it| it.0.clone())));
                put_all(into, &Vec::from_iter(came.items.iter().map(|it| it.1.clone())));
                put_all(into, &came.bodies);
            }
            Said::Again(after) => into.extend([2, after as u8]),
            Said::OnItsOwn(why) => {
                into.push(3);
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
            0 => Said::Found(take_found(from)?),
            1 => {
                let (found, has_come) = (take_found(from)?, take_number(from)? == 1);
                let (modules, opened) = (take_all(from)?, take_all(from)?);
                let items = take_all(from)?.into_iter().zip(take_all(from)?).collect();
                let came = ToLoad { modules, opened, items, bodies: take_all(from)? };
                Said::FromNothing(found, has_come.then_some(came))
            }
            2 => {
                let after = from.split_off_first()?;
                let all = [After::ErrorsInLayers, After::ErrorsWithFewMounts, After::AcceptedOverFiles];
                Said::Again(all.into_iter().find(|it| *it as u8 == *after)?)
            }
            3 => Said::OnItsOwn(String::from_utf8(take(from)?.to_vec()).ok()?),
            _ => return None,
        };
        rest.is_empty().then_some(said)
    }
}

/// A crate's check computes and describes nothing.
fn put_found(into: &mut Vec<u8>, found: Result<Accepted, Vec<Error>>) {
    match found {
        Ok(it) => {
            into.push(0);
            put(into, &it.interface);
        }
        Err(errors) => {
            into.push(1);
            put_number(into, errors.len());
            errors.iter().for_each(|it| it.put(into));
        }
    }
}

fn take_found(from: &mut &[u8]) -> Option<Result<Accepted, Vec<Error>>> {
    Some(match from.split_off_first()? {
        0 => Ok(Accepted { interface: take(from)?.to_vec(), ..Accepted::default() }),
        _ => Err((0..take_number(from)?).map(|_| Error::take(from)).collect::<Option<_>>()?),
    })
}

pub(crate) fn put_number(into: &mut Vec<u8>, number: usize) {
    into.extend((number as u64).to_le_bytes());
}

pub(crate) fn take_number(from: &mut &[u8]) -> Option<usize> {
    usize::try_from(u64::from_le_bytes(*from.split_off(..8)?.first_chunk()?)).ok()
}

pub(crate) fn put(into: &mut Vec<u8>, bytes: &[u8]) {
    put_number(into, bytes.len());
    into.extend(bytes);
}

pub(crate) fn take<'a>(from: &mut &'a [u8]) -> Option<&'a [u8]> {
    let length = take_number(from)?;
    from.split_off(..length)
}

fn put_all(into: &mut Vec<u8>, all: &[String]) {
    put_number(into, all.len());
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

    /// What [`Said::send`] writes, and then what [`Said::read`] makes of it after `harm`.
    fn read_after(harm: impl FnOnce(&mut Vec<u8>)) -> Option<Said> {
        let found = Ok(Accepted { interface: b"an interface".to_vec(), ..Accepted::default() });
        let mut bytes = Said::Found(found).into_bytes();
        harm(&mut bytes);
        Said::read(&bytes)
    }

    #[test]
    fn a_report_is_read_whole_or_not_at_all() {
        let whole = read_after(|_| {});
        assert!(matches!(whole, Some(Said::Found(Ok(it))) if it.interface == b"an interface"));
        for left in 0..read_after_length() {
            assert!(read_after(|it| it.truncate(left)).is_none(), "{left}");
        }
        for at in 0..read_after_length() {
            assert!(read_after(|it| it[at] ^= 1).is_none(), "{at}");
        }
        assert!(read_after(|it| it.push(0)).is_none());
    }

    fn read_after_length() -> usize {
        let mut length = 0;
        read_after(|it| length = it.len());
        length
    }
}
