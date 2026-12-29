// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that holds the library, and runs each step of its host in a copy of itself.
//!
//! **The process that goes on never sees a program.** It has the folders and the interfaces of the crates below, in a project with
//! no crate in it ([`hold`]), and what antt loaded of them ([`check_after_loading`]). A step begins in the copy, on a thread of its
//! own, and all that it reads and makes ends with the copy. What comes back is how it ended, in words ([`tell`]), and from the
//! first steps the names of what antt loaded and the numbers of the pages that were written.
//!
//! **A copy writes in a new folder of its own** ([`step_folder`]). Only this process puts a result in its place, once the step has
//! passed and the library's files are still those that it read ([`key`]).
//!
//! **Whatever goes wrong with a copy, this process says so and runs no further step.** Its caller begins anew.
//!
//! While the host waits, a **spare** copy is ready: it has done what no step's crate has a part in, and then waits as well
//! ([`wait_for_job`]).

mod folders;
mod key;
mod waiting;

use std::cell::Cell;
use std::cell::RefCell;
use std::io::PipeReader;
use std::io::PipeWriter;
use std::io::Read;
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
use std::time::Instant;

use antt_elab::plugin::Plugin;
use antt_elab::session::Job;
use antt_elab::session::Served;
use antt_elab::session::ToLoad;
use antt_elab::session::check_after_loading;
use antt_process_sys::copies::Sleepers;
use antt_process_sys::copies::makes_own;
use antt_process_sys::copies::own_pages;
use antt_process_sys::copies::own_thread;
use antt_process_sys::copies::read_all;
use antt_process_sys::copies::wait_for;
use antt_process_sys::exit_now;
use antt_terms::STACK_BYTES;
use antt_terms::StackBudget;
use antt_text::hash::Sha256;

use crate::check::ABOVE_ALL;
use crate::check::Attempt;
use crate::check::FreedAside;
use crate::check::Leaves;
use crate::check::Run;
use crate::check::finish;
use crate::check::options;
use crate::check::prepare_process;
use crate::check::report_of;
use crate::check::resolver;
use crate::interface::Interface;
use crate::library::Library;
use crate::library::Source;
use crate::outline::Names;
use crate::pieces::Pieces;
use crate::project::DAMAGED;
use crate::project::Project;
use crate::report::Error;
use crate::report::Report;

use folders::Folders;
use key::Key;
use waiting::WAITING;
use waiting::Waiting;

/// What the host does for one step. It runs in a copy of the process, and says by [`tell`] how it ended.
pub type Step = extern "C" fn();

/// Gives the answer to the last step ([`last`]), or waits for the next. Whether there is to be another step. Both run in the process
/// that goes on, between two copies.
pub type Ask = extern "C" fn() -> bool;

/// A process that serves for long is begun anew now and then, in case something gathers in it that nobody has thought of.
const MOST_STEPS: usize = 500;
const LONGEST: Duration = Duration::from_secs(8 * 60 * 60);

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

/// For a step, as the last thing that it does. All that it writes is written and closed by then.
pub fn tell(is_ok: bool, said: &str) {
    *lock(&LAST) = Some(Stepped { has_run: true, is_ok, said: said.to_string() });
}

pub fn last() -> Stepped {
    lock(&LAST).clone().unwrap_or_else(|| Stepped::not_run("no step has run"))
}

/// In a copy: the folder that its step writes in.
static STEP_FOLDER: OnceLock<PathBuf> = OnceLock::new();

/// A step writes `output` there, and gives antt `output.cache`. Nothing else that it writes is kept.
pub fn step_folder() -> Names {
    Names(STEP_FOLDER.get().map(|it| it.to_string_lossy().into_owned()).into_iter().collect())
}

/// In a spare, what comes when there is a step to run.
static GO: Mutex<Option<PipeReader>> = Mutex::new(None);

/// A step calls this before it reads anything of its crate. In a spare it returns when there is something to do.
pub fn wait_for_job() {
    if let Some(it) = WAITING.get() {
        return it.waits();
    }
    let Some(mut go) = lock(&GO).take() else {
        return;
    };
    crate::trial_mark("spare: ready");
    if go.read_exact(&mut [0]).is_err() {
        // The process that holds the library wants no more.
        exit_now(0);
    }
    crate::stacks::watch_from_beside();
    crate::trial_mark("spare: goes");
}

static FROM_HELD: AtomicUsize = AtomicUsize::new(0);

/// How many steps had a check that went on from what the process holds.
pub fn from_held() -> usize {
    FROM_HELD.load(Ordering::Relaxed)
}

/// What this process is to hold, and what it is made from.
#[derive(Default)]
struct Held {
    key: Key,
    problem: Option<String>,
    shape: Option<Shape>,
}

static HELD: Mutex<Option<Held>> = Mutex::new(None);

/// Names a file that the host reads for its library, or a folder of such, before it reads any of it.
pub fn watch(path: &str) {
    let mut held = lock(&HELD);
    let held = held.get_or_insert_default();
    if let Err(why) = held.key.add(path) {
        held.problem.get_or_insert(why);
    }
}

/// Holds a project's folders and interfaces, for [`serve`]. It has nothing else.
pub fn hold(library: &mut Project) {
    // A copy can't wait for them.
    let looked = std::mem::take(&mut library.looking_for_damage);
    let was_looked = looked.into_iter().fold(true, |all, it| it.join().is_ok() && all);
    if !was_looked || library.interfaces.iter().any(|(it, _)| it.was_found_damaged()) {
        library.problems.push(DAMAGED.to_string());
    }
    let own = std::env::current_exe().map_err(|why| why.to_string());
    let mut held = lock(&HELD);
    let held = held.get_or_insert_default();
    if let Err(why) = own.and_then(|it| held.key.add(&it.to_string_lossy())) {
        held.problem.get_or_insert(why);
    }
    held.shape = Some(Shape::of(library));
}

/// How the last step ended, once there is to be no other.
static END: OnceLock<Stepped> = OnceLock::new();

/// Set as the last thing before the thread that called [`serve`] sleeps.
static SLEEPS: AtomicBool = AtomicBool::new(false);

/// Runs steps until the host wants no more, or something goes wrong. Returns how the last one ended.
///
/// The caller's thread and the process's first one sleep meanwhile. Nobody else may live. A step's thread gets a stack of
/// `stack_bytes`. `make_room` removes the old output, or says why it can't. After a step that passes, `output` has what it wrote, and `output.cache` antt's files.
pub fn serve(step: Step, answer: Ask, wait: Ask, make_room: Ask, output: &str, stack_bytes: usize) -> Stepped {
    let Some(Held { key, problem, shape: Some(shape) }) = lock(&HELD).take() else {
        return Stepped::not_run("this process holds nothing");
    };
    if let Some(problem) = problem.as_ref().or(shape.project.problems.first()) {
        return Stepped::not_run(problem);
    }
    if key.count() == 0 {
        return Stepped::not_run("nobody said what the library is read from");
    }
    let folders = match Folders::beside(output) {
        Ok(it) => it,
        Err(why) => return Stepped::not_run(format!("can't make a folder beside {output}: {why}")),
    };
    crate::trial_mark(&format!("the key has {} files and folders", key.count()));
    prepare_process();
    crate::stacks::end_parsers();
    if crate::trial_is_set("TRIAL_WAITS") {
        let host = Host { step, answer, wait, make_room, stack_bytes };
        return waiting::serve(shape, Waiting::new(key, folders, host, output));
    }

    let mut waiting = vec![own_thread(), std::process::id()];
    waiting.dedup();
    let theirs = folders.clone();
    let run = move || {
        let _tells = TellsOfAFault;
        while !SLEEPS.load(Ordering::Acquire) {
            std::thread::sleep(Duration::from_micros(100));
        }
        let stepped = match Sleepers::new(&waiting) {
            Err(why) => Stepped::not_run(why),
            Ok(sleepers) => {
                let host = Host { step, answer, wait, make_room, stack_bytes };
                let (pages, last, count) = Default::default();
                let began = Instant::now();
                Steps { sleepers, host, key, folders: theirs, pages, last, count, began }.serve(shape)
            }
        };
        end(stepped)
    };
    let end = match Builder::new().stack_size(STACK_BYTES).spawn(run) {
        Ok(_) => {
            SLEEPS.store(true, Ordering::Release);
            END.wait().clone()
        }
        Err(why) => Stepped::not_run(why),
    };
    folders.remove();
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

    /// antt compares the interfaces and the options. That the files are the same is for [`key`] to say.
    fn serves(&self, project: &Project) -> bool {
        self.project.hashed.intact().is_ok()
            && self.project.folders == project.folders
            && self.project.caches == project.caches
            && project.axioms.is_empty()
    }
}

/// How a step begins.
#[derive(Clone, Copy, Default)]
struct Start {
    /// Whether its first check goes on from what is loaded.
    from_held: bool,
    /// Whether it says what antt loaded, or which pages it wrote.
    tells: bool,
}

#[derive(Clone, Copy)]
struct Host {
    step: Step,
    answer: Ask,
    wait: Ask,
    make_room: Ask,
    stack_bytes: usize,
}

/// Pages, from where to where.
type Pages = Vec<(u64, u64)>;

struct Steps {
    sleepers: Sleepers,
    host: Host,
    key: Key,
    folders: Folders,
    /// Those that the first step wrote which went on from what is loaded.
    pages: RefCell<Pages>,
    /// The copy that sent the last answer, until it has ended.
    last: RefCell<Option<Copied>>,
    count: Cell<usize>,
    began: Instant,
}

/// Another copy of this process.
struct Copied {
    number: u32,
    from: PipeReader,
    /// For a spare.
    go: Option<PipeWriter>,
    folder: PathBuf,
}

enum Side {
    /// This is the copy, in which the step has begun.
    Here(InACopy),
    There(Copied),
}

impl Steps {
    /// The thread that copies the process.
    fn serve(self, shape: Shape) -> Stepped {
        let steps = Rc::new(self);
        loop {
            let copy = match steps.copied(Start { from_held: false, tells: true }, false) {
                Ok(Side::Here(copy)) => copy.answers_from_nothing(),
                Ok(Side::There(copy)) => copy,
                Err(why) => return Stepped::not_run(why),
            };
            let (stepped, came) = match steps.outcome(copy) {
                Ok(it) => it,
                Err(why) => return Stepped::not_run(why),
            };
            if !steps.answers(&stepped) {
                return stepped;
            }
            if let Err(why) = steps.last_has_ended() {
                return Stepped::not_run(why);
            }
            if let Some(came) = came {
                return Stepped::not_run(steps.clone().serve_from_what_is_held(shape, came));
            }
            match steps.has_another() {
                Ok(true) => {}
                Ok(false) => return stepped,
                Err(why) => return Stepped::not_run(why),
            }
        }
    }

    fn answers(&self, stepped: &Stepped) -> bool {
        *lock(&LAST) = Some(stepped.clone());
        (self.host.answer)()
    }

    fn has_another(&self) -> Result<bool, String> {
        crate::trial_mark("between two steps");
        if !(self.host.wait)() {
            return Ok(false);
        }
        if self.count.get() >= MOST_STEPS || self.began.elapsed() > LONGEST {
            return Err("this process has served for long enough; start another one".to_string());
        }
        Ok(true)
    }

    /// It returns only if something goes wrong.
    fn serve_from_what_is_held(self: Rc<Self>, mut shape: Shape, came: ToLoad) -> String {
        let folder = match self.folders.for_loading() {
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
        loop {
            let start = Start { from_held: true, tells: self.pages.borrow().is_empty() };
            let spare = match self.copied(start, true) {
                Ok(Side::Here(copy)) => return copy,
                Ok(Side::There(spare)) => spare,
                Err(why) => end(Stepped::not_run(why)),
            };
            let outcome = self.last_has_ended().and_then(|()| self.has_another()).and_then(|it| match it {
                // (without its word, the spare ends)
                false => end(stepped.clone()),
                true => spare.begins(),
            });
            stepped = match outcome.and_then(|spare| self.outcome(spare)) {
                Ok((stepped, _)) => stepped,
                Err(why) => end(Stepped::not_run(why)),
            };
            if !self.answers(&stepped) {
                end(stepped);
            }
        }
    }

    /// The answer went out while the copy was ending.
    fn last_has_ended(&self) -> Result<(), String> {
        let Some(Copied { number, folder, .. }) = self.last.take() else {
            return Ok(());
        };
        let ended_well = wait_for(number);
        _ = std::fs::remove_dir_all(folder);
        match ended_well {
            true => Ok(()),
            false => Err("the copy that gave the last answer didn't end as it should".to_string()),
        }
    }

    /// Waits for what a copy says. If its step has passed, puts the result in its place.
    ///
    /// The host answers after this. By then the copy has written and closed all of its files and has nothing left to do but to end.
    fn outcome(&self, mut copy: Copied) -> Result<(Stepped, Option<ToLoad>), String> {
        let first_look = self.clear().and_then(|()| self.key.look());
        crate::trial_mark("looked at the library, beside the copy");
        let bytes = read_all(&mut copy.from, copy.number, STUCK_AFTER);
        crate::trial_mark("the copy's answer is here");
        let Some(said) = bytes.ok().and_then(|it| Said::read(&it)) else {
            _ = wait_for(copy.number);
            return Err("the copy of the process that ran this step broke off".to_string());
        };
        let folder = copy.folder.clone();
        *self.last.borrow_mut() = Some(copy);
        if !said.stepped.has_run {
            return Err(said.stepped.said);
        }
        first_look?;
        self.key.look()?;
        crate::trial_mark("looked at the library again");
        if said.stepped.is_ok {
            let cannot = |why| format!("can't put the step's result in its place: {why}");
            self.folders.put_in_place(&folder).map_err(cannot)?;
        }
        crate::trial_mark("the result is in its place");
        FROM_HELD.fetch_add(usize::from(said.was_from_held), Ordering::Relaxed);
        if !said.pages.is_empty() {
            *self.pages.borrow_mut() = said.pages;
        }
        Ok((said.stepped, said.came))
    }

    fn clear(&self) -> Result<(), String> {
        self.folders.clear().map_err(|why| format!("can't remove the last step's result: {why}"))
    }

    fn copied(&self, start: Start, is_spare: bool) -> Result<Side, String> {
        let cannot = |why: std::io::Error| format!("this process can't copy itself: {why}");
        self.count.set(self.count.get() + 1);
        let folder = self.folders.for_step(self.count.get()).map_err(cannot)?;
        let (from, to) = std::io::pipe().map_err(cannot)?;
        let (go, to_go) = is_spare.then(std::io::pipe).transpose().map_err(cannot)?.unzip();
        let Some(number) = self.sleepers.copy().map_err(cannot)? else {
            // (as long as it had an end of its own to write to, a spare wouldn't see that nobody else has one)
            drop((from, to_go, self.last.take()));
            *lock(&GO) = go;
            if is_spare {
                crate::trial_mark("spare: begins");
                let given = makes_own(&self.pages.borrow());
                crate::trial_mark(&format!("spare: has {} KiB of its own", given >> 10));
            }
            if self.folders.begin(&folder).is_err() || STEP_FOLDER.set(folder).is_err() {
                exit_now(1);
            }
            crate::trial_mark("copy: has antt's files");
            return Ok(Side::Here(InACopy::begin(self.host, start, Some(to))));
        };
        Ok(Side::There(Copied { number, from, go: to_go, folder }))
    }
}

impl Copied {
    /// Tells a spare one that there is a step to run.
    fn begins(self) -> Result<Copied, String> {
        crate::trial_mark("asked for");
        match self.go.as_ref().map(|mut it| it.write_all(&[1])) {
            Some(Ok(())) => Ok(self),
            _ => {
                _ = wait_for(self.number);
                Err("the copy of the process that waited for this step has ended".to_string())
            }
        }
    }
}

/// How long a copy may use no processor time.
const STUCK_AFTER: Duration = Duration::from_secs(30);

/// Whether this process is a copy, which ends without tidying up.
static ENDS_SOON: AtomicBool = AtomicBool::new(false);

pub(crate) fn ends_soon() -> bool {
    ENDS_SOON.load(Ordering::Relaxed)
}

/// A crate's project, its cache, and how many threads it may use.
type Question = (Project, PathBuf, usize);

/// To the thread that has the library, with where the answer goes. Only a copy has one.
static ASKS: Mutex<Option<Sender<(Question, Sender<Report>)>>> = Mutex::new(None);

const NO_WAIT: &str = "a step in a spare copy didn't wait for its job";

/// What such a step has read may be older than the job.
fn has_not_waited() -> bool {
    lock(&GO).is_some() || WAITING.get().is_some_and(|it| !it.has_waited())
}

/// Gives the question back if this process isn't a copy.
pub(super) fn check(question: Question) -> Result<Report, Question> {
    let Some(asks) = lock(&ASKS).clone() else {
        return Err(question);
    };
    let refused = |why: &str| Ok(Report(Err(vec![Error::without_location(why.to_string())])));
    if has_not_waited() {
        return refused(NO_WAIT);
    }
    if STEP_FOLDER.get().is_none_or(|it| !question.1.starts_with(it)) {
        return refused("a step gave antt a folder that isn't its own");
    }
    let (answers, answer) = channel();
    asks.send((question, answers)).map_err(|it| it.0.0)?;
    answer.recv().or_else(|_| refused("the thread that has the library ended"))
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
    start: Start,
    was_from_held: AtomicBool,
    came: Mutex<Option<ToLoad>>,
}

impl Outcome {
    /// The process ends here, with this as its last deed. If something goes wrong, the other one sees no whole message.
    fn send(&self, stepped: Stepped) -> ! {
        if let Some(waiting) = WAITING.get() {
            let was_from_held = self.was_from_held.load(Ordering::Relaxed);
            waiting.ends(stepped, was_from_held, lock(&self.came).take())
        }
        let Some(mut to) = lock(&self.to).take() else {
            // The other thread is about to end the process.
            stay()
        };
        if has_not_waited() {
            exit_now(1);
        }
        let was_from_held = self.was_from_held.load(Ordering::Relaxed);
        let pages = if self.start.tells && was_from_held { own_pages() } else { Vec::new() };
        let came = lock(&self.came).take();
        let was_sent = to.write_all(&Said { stepped, was_from_held, came, pages }.into_bytes()).is_ok();
        // The other one goes on when this closes. Nothing is left to do here but to end.
        drop(to);
        exit_now(u8::from(!was_sent))
    }
}

impl InACopy {
    /// Without `to`, this is no copy but a process that waits for its one step ([`waiting`]).
    fn begin(host: Host, start: Start, to: Option<PipeWriter>) -> InACopy {
        crate::trial_mark("copy: begins");
        ENDS_SOON.store(true, Ordering::Relaxed);
        if !has_not_waited() {
            crate::stacks::watch_from_beside();
        }
        *lock(&LAST) = None;
        let (asks, questions) = channel();
        *lock(&ASKS) = Some(asks);
        let outcome = Arc::new(Outcome {
            to: Mutex::new(to),
            start,
            was_from_held: AtomicBool::new(false),
            came: Mutex::new(None),
        });
        let theirs = outcome.clone();
        let run = move || {
            (host.step)();
            crate::trial_mark("copy: its step has ended");
            // A step that says nothing counts as one that broke off.
            let stepped = lock(&LAST).take().unwrap_or_else(|| exit_now(1));
            theirs.send(stepped)
        };
        if Builder::new().stack_size(host.stack_bytes).spawn(run).is_err() {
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
        let tells = self.start.tells && !self.start.from_held && is_a_crates(&project);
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
        crate::trial_mark("facade: is asked");
        if !self.start.from_held || !is_a_crates(&question.0) || !shape.serves(&question.0) {
            _ = asker.send(self.answer_from_nothing(question));
            self.answers_from_nothing();
        }
        let (project, cache, threads) = question;
        let begun = Run::new(project, cache, threads, stack).and_then(|mut run| {
            crate::trial_mark("facade: a run");
            run.tells_what_came = WAITING.get().is_some();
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
        crate::trial_mark("facade: antt has checked");
        let found = match served {
            Ok(Served::OnItsOwn(why)) => {
                self.outcome.send(Stepped::not_run(format!("what this process holds can't serve this step: {why}")))
            }
            Err(refused) => Err(vec![Error::without_location(refused.to_string())]),
            Ok(Served::Checked(mut checked)) => {
                if let Some(came) = checked.came.take() {
                    *lock(&self.outcome.came) = Some(came);
                }
                attempt.checked = FreedAside(Some(*checked));
                let ended = run.noted(attempt);
                run.intact().and(ended).and_then(|attempt| match run.after(&attempt) {
                    // As in any process, a second attempt begins from nothing.
                    Some(after) => {
                        run.prepare(after, attempt)?;
                        run.to_the_end(|_| {})
                    }
                    None => finish(run, attempt),
                })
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
struct Said {
    stepped: Stepped,
    /// Whether it had a check that went on from what is loaded.
    was_from_held: bool,
    came: Option<ToLoad>,
    pages: Pages,
}

const HASH_LENGTH: usize = 32;

impl Said {
    fn into_bytes(self) -> Vec<u8> {
        let mut bytes = vec![0; HASH_LENGTH];
        let into = &mut bytes;
        let Said { stepped, was_from_held, came, pages } = self;
        into.extend([stepped.has_run, stepped.is_ok, was_from_held, came.is_some()].map(u8::from));
        put(into, stepped.said.as_bytes());
        let came = came.unwrap_or_default();
        put_all(into, &came.modules);
        put_all(into, &came.opened);
        put_all(into, &Vec::from_iter(came.items.iter().map(|it| it.0.clone())));
        put_all(into, &Vec::from_iter(came.items.iter().map(|it| it.1.clone())));
        put_all(into, &came.bodies);
        into.extend(pages.iter().flat_map(|it| [it.0, it.1]).flat_map(u64::to_le_bytes));
        let hash = Sha256::digest(&bytes[HASH_LENGTH..]).0;
        bytes[..HASH_LENGTH].copy_from_slice(&hash);
        bytes
    }

    fn read(bytes: &[u8]) -> Option<Said> {
        let (hash, mut rest) = bytes.split_at_checked(HASH_LENGTH)?;
        if Sha256::digest(rest).0 != *hash {
            return None;
        }
        let from = &mut rest;
        let [has_run, is_ok, was_from_held, has_come] = from.split_off(..4)?.first_chunk()?.map(|it| it == 1);
        let said = String::from_utf8(take(from)?.to_vec()).ok()?;
        let (modules, opened) = (take_all(from)?, take_all(from)?);
        let items = take_all(from)?.into_iter().zip(take_all(from)?).collect();
        let came = ToLoad { modules, opened, items, bodies: take_all(from)? };
        let (pages, []) = rest.as_chunks::<16>() else {
            return None;
        };
        let number = |it: &[u8]| Some(u64::from_le_bytes(*it.first_chunk()?));
        let pages = pages.iter().map(|it| Some((number(it)?, number(&it[8..])?)));
        Some(Said {
            stepped: Stepped { has_run, is_ok, said },
            was_from_held,
            came: has_come.then_some(came),
            pages: pages.collect::<Option<_>>()?,
        })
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
        let said = Said { stepped, was_from_held: true, came: None, pages: vec![(4096, 8192)] };
        let mut bytes = said.into_bytes();
        harm(&mut bytes);
        Said::read(&bytes)
    }

    #[test]
    fn a_report_is_read_whole_or_not_at_all() {
        let whole = read_after(|_| {});
        assert!(whole.is_some_and(|it| {
            it.was_from_held && it.came.is_none() && it.pages == [(4096, 8192)] && it.stepped.is_ok && it.stepped.said == "how it ended"
        }));
        let mut length = 0;
        read_after(|it| length = it.len());
        for at in 0..length {
            assert!(read_after(|it| it.truncate(at)).is_none(), "{at}");
            assert!(read_after(|it| it[at] ^= 1).is_none(), "{at}");
        }
        assert!(read_after(|it| it.push(0)).is_none());
    }
}
