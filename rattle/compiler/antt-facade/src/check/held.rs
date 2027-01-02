// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A process that holds the library, and runs each step of its host in a copy of itself.
//!
//! **The process that goes on never sees a program.** It has the folders and the interfaces of the crates below, in a project with
//! no crate in it ([`before_serving`]), and what antt loaded of them ([`check_after_loading`]). A step begins in the copy, on a thread of its
//! own, and all that it reads and makes ends with the copy. What comes back is how it ended, in words ([`tell`]), and from the
//! first steps the names of what antt loaded.
//!
//! **A copy writes in a new folder of its own** ([`step_folder`]). Only this process puts a result in its place, once the step has
//! passed and the library's files are still those that it read ([`key`]).
//!
//! **Whatever goes wrong with a copy, this process says so and runs no further step.** Its caller begins anew.

mod folders;
mod key;

use std::cell::RefCell;
use std::io::PipeReader;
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
use std::pin::Pin;
use std::task::{Context, Poll, Waker};
use std::time::Duration;
use std::time::Instant;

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

/// A process that serves for long is begun anew now and then, in case something gathers in it that nobody has thought of.
const MOST_STEPS: usize = 500;
const LONGEST: Duration = Duration::from_secs(8 * 60 * 60);

/// How a step ended.
#[derive(Clone)]
pub struct Stepped {
    has_run: bool,
    is_ok: bool,
    said: String,
    /// See [`Stepped::file`]. A copy has none.
    file: String,
}

impl Stepped {
    fn not_run(why: impl ToString) -> Stepped {
        Stepped { has_run: false, is_ok: false, said: why.to_string(), file: String::new() }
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

    /// The file that got the output's name, if one did: its device, inode and size, and the seconds and nanoseconds of its last
    /// change. Something else can have that name by now, so its maker knows it only by these.
    pub fn file(&self) -> &str {
        &self.file
    }
}

/// In the process that goes on: how the last step ended. In a copy: what its step told.
static LAST: Mutex<Option<Stepped>> = Mutex::new(None);

/// Once a copy has lost its checker or asked it to use another folder, even the host's
/// report cannot turn that into an answer. A refusal of a proof leaves the checker usable.
fn record(last: &mut Option<Stepped>, step: Stepped) {
    if last.as_ref().is_none_or(Stepped::has_run) {
        *last = Some(step);
    }
}

/// For a step, as the last thing that it does. All that it writes is written and closed by then.
pub fn tell(is_ok: bool, said: &str) {
    record(&mut lock(&LAST), Stepped { has_run: true, is_ok, said: said.to_string(), file: String::new() });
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

static FROM_HELD: AtomicUsize = AtomicUsize::new(0);

/// How many steps had a check that went on from what the process holds.
pub fn from_held() -> usize {
    FROM_HELD.load(Ordering::Relaxed)
}

/// What this process is to hold, and what it is made from.
struct Held {
    key: Key,
    problem: Option<String>,
    shape: Option<Shape>,
}

impl Default for Held {
    /// Watch the running compiler even if the host checks an output before naming any other input.
    fn default() -> Self {
        let mut key = Key::default();
        let own = std::env::current_exe().map_err(|why| why.to_string());
        let problem = own.and_then(|it| key.add(&it)).err();
        Self { key, problem, shape: None }
    }
}

static HELD: Mutex<Option<Held>> = Mutex::new(None);

/// Names a file that the host reads for its library, or a folder of such, before it reads any of it.
pub fn watch(path: &str) {
    let mut held = lock(&HELD);
    let held = held.get_or_insert_default();
    if let Err(why) = held.key.add(path.as_ref()) {
        held.problem.get_or_insert(why);
    }
}

/// Check the destination before the host clears it. The same directory may have many names.
pub fn output_problem(output: &str) -> Names {
    let mut held = lock(&HELD);
    let held = held.get_or_insert_default();
    if let Some(why) = &held.problem {
        return Names(vec![why.clone()]);
    }
    if let Err(why) = held.key.check_output(output) {
        return Names(vec![why]);
    }
    Names(folders::paths(output.as_ref()).err().map(|why| why.to_string()).into_iter().collect())
}

/// Holds a project's folders and interfaces, for [`serve`]. It has nothing else.
fn hold(library: &mut Project) {
    // A copy can't wait for them.
    let looked = std::mem::take(&mut library.looking_for_damage);
    let was_looked = looked.into_iter().fold(true, |all, it| it.join().is_ok() && all);
    if !was_looked || library.interfaces.iter().any(|(it, _)| it.was_found_damaged()) {
        library.problems.push(DAMAGED.to_string());
    }
    lock(&HELD).get_or_insert_default().shape = Some(Shape::of(library));
}

/// The caller and the process's first thread wait for the one that serves. A process can serve only once.
static WAITING: OnceLock<Vec<u32>> = OnceLock::new();
static STARTED: AtomicBool = AtomicBool::new(false);

/// Called from the thread that starts the host and waits for it. Joins any readers of the interfaces.
pub fn before_serving(library: &mut Project) {
    hold(library);
    prepare_process();
    crate::stacks::end_parsers();
    let mut waiting = vec![own_thread(), std::process::id()];
    waiting.dedup();
    _ = WAITING.set(waiting);
}

// A loaded check and its stack budget must stay on the thread that began them.
// A copy keeps that thread. The caller runs its step on another one in the copy.
thread_local! {
    static SESSION: RefCell<Option<Steps>> = const { RefCell::new(None) };
    static HERE: RefCell<Option<InACopy>> = const { RefCell::new(None) };
}

/// The caller gave the host room for the checker's stack as well as its own.
/// Returns true in the copy. In the parent, [`last`] gives the result after the copy has ended.
/// A refusal to make room for another step must not remove anything at the old name.
pub fn serve(output: &str, writes_output: bool, room: bool) -> bool {
    let step = SESSION.with_borrow_mut(|place| {
        if !room {
            return Err("an old result is in the way".to_string());
        }
        if place.is_none() {
            *place = Some(Steps::begin(output, writes_output)?);
        }
        let steps = place.as_mut().expect("just begun");
        if !steps.folders.matches(output, writes_output) {
            return Err("the output name, working directory or whether to write it changed between steps".into());
        }
        steps.next()
    });
    let stepped = match step {
        Ok(None) => return true,
        Ok(Some(stepped)) => stepped,
        Err(why) => {
            stop_serving();
            Stepped::not_run(why)
        }
    };
    *lock(&LAST) = Some(stepped);
    false
}

/// Only in the copy, once the host has tried to start its step.
pub fn serve_copy(started: bool) {
    let Some(copy) = HERE.take() else {
        return;
    };
    if !started {
        exit_now(1);
    }
    let Some(mut steps) = SESSION.take() else {
        exit_now(1);
    };
    let Some(loaded) = steps.loaded.take() else {
        copy.answers_from_nothing()
    };
    let (job, run, attempt) = copy.first_job(&steps.shape, loaded.stack);
    let timing = super::times::start();
    let served = loaded.check(job);
    if let (Some(began), Ok(Served::Checked(done))) = (timing, &served) {
        super::times::report(began, done, run.threads);
    }
    copy.ends_first_job(run, attempt, served)
}

/// Only in the copy, as the last thing the host's step does. A step that didn't tell how it went has broken off.
pub fn end_step() {
    if let Some(outcome) = OUTCOME.get() {
        let stepped = lock(&LAST).take().unwrap_or_else(|| exit_now(1));
        outcome.send(stepped)
    }
}

/// In the parent after the last step, or if the host could not start.
pub fn stop_serving() {
    if !ends_soon() {
        STARTED.store(true, Ordering::Release);
        // Before the first step, the interfaces are still staged here.
        let staged = lock(&HELD).take();
        drop(staged);
        drop(SESSION.take());
    }
}

fn stay() -> ! {
    loop {
        std::thread::park();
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
            && project.hashed.intact().is_ok()
            && self.project.hashed.libraries == project.hashed.libraries
            && self.project.folders == project.folders
            && self.project.caches == project.caches
            && project.axioms.is_empty()
    }
}

/// A suspended check has looked at the libraries and nothing of a program. Poll once
/// to get there and once more in a copy, after giving it a job.
struct Loaded {
    stack: StackBudget,
    next: Rc<RefCell<Option<Job>>>,
    check: Pin<Box<dyn Future<Output = Result<Served, String>>>>,
}

impl Loaded {
    fn begin(shape: &mut Shape, folder: PathBuf, came: ToLoad) -> Result<Loaded, String> {
        let stack = StackBudget::at_thread_entry(STACK_BYTES);
        let below = std::mem::take(&mut shape.interfaces).into_iter();
        let options = options(&shape.project, below, &Leaves::Interface(String::new()), folder, 1, stack);
        let (libraries, resolver) = resolver(&mut shape.project)?;
        let next = Rc::new(RefCell::new(None::<Job>));
        let theirs = next.clone();
        let request = std::future::poll_fn(move |_| theirs.take().map_or(Poll::Pending, Poll::Ready));
        let check = Box::pin(async move {
            let _libraries = libraries;
            check_after_loading(came, resolver, options, request).await.map_err(|why| why.to_string())
        });
        let mut loaded = Loaded { stack, next, check };
        match loaded.poll() {
            Poll::Pending => Ok(loaded),
            Poll::Ready(Ok(Served::OnItsOwn(why))) => Err(why),
            Poll::Ready(Ok(Served::Checked(_))) => Err("a check ended before getting a job".into()),
            Poll::Ready(Err(why)) => Err(why),
        }
    }

    fn poll(&mut self) -> Poll<Result<Served, String>> {
        self.check.as_mut().poll(&mut Context::from_waker(Waker::noop()))
    }

    fn check(mut self, job: Job) -> Result<Served, String> {
        self.next.replace(Some(job));
        match self.poll() {
            Poll::Ready(done) => done,
            Poll::Pending => Ok(Served::OnItsOwn("a check asked for a second job".into())),
        }
    }
}

struct Steps {
    sleepers: Sleepers,
    key: Key,
    folders: Folders,
    count: usize,
    began: Instant,
    shape: Shape,
    came: Option<ToLoad>,
    loaded: Option<Loaded>,
}

struct Copied {
    number: u32,
    from: PipeReader,
    folder: PathBuf,
}

enum Side {
    Here(InACopy),
    There(Copied),
}

impl Steps {
    fn begin(output: &str, writes_output: bool) -> Result<Steps, String> {
        if STARTED.swap(true, Ordering::AcqRel) {
            return Err("a process can serve steps only once".into());
        }
        let Some(Held { key, problem, shape: Some(shape) }) = lock(&HELD).take() else {
            return Err("this process holds nothing".into());
        };
        if let Some(problem) = problem.as_ref().or(shape.project.problems.first()) {
            return Err(problem.clone());
        }
        if key.count() == 0 {
            return Err("nobody said what the library is read from".into());
        }
        key.check_output(output)?;
        let waiting = WAITING.get().ok_or("no thread is waiting for this one")?;
        let sleepers = Sleepers::new(waiting).map_err(|why| why.to_string())?;
        let folders = Folders::beside(output, writes_output)
            .map_err(|why| format!("can't make a folder beside {output}: {why}"))?;
        Ok(Steps { sleepers, key, folders, shape, count: 0, began: Instant::now(), came: None, loaded: None })
    }

    /// Returns None in the copy. Its host can then start the step with an ordinary call.
    fn next(&mut self) -> Result<Option<Stepped>, String> {
        if self.count >= MOST_STEPS || self.began.elapsed() > LONGEST {
            return Err("this process has served for long enough; start another one".into());
        }
        self.clear()?;
        self.key.look()?;
        if let Some(came) = self.came.take() {
            let folder = self.folders.for_loading().map_err(|why| why.to_string())?;
            self.loaded = Some(Loaded::begin(&mut self.shape, folder, came)?);
        }
        let mut copy = match self.copied(self.loaded.is_some())? {
            Side::Here(copy) => {
                HERE.set(Some(copy));
                return Ok(None);
            }
            Side::There(copy) => copy,
        };
        let bytes = read_all(&mut copy.from, copy.number, STUCK_AFTER);
        let ended_well = wait_for(copy.number);
        let result = bytes
            .map_err(|why| format!("can't read the step's answer: {why}"))
            .and_then(|it| {
                let said = Said::read(&it);
                if said.as_ref().is_some_and(|it| it.stepped.has_run) && !ended_well {
                    return Err("the copy that gave the last answer didn't end as it should".to_string());
                }
                self.checked_step(said, &copy.folder)
            });
        _ = std::fs::remove_dir_all(copy.folder);
        let (stepped, came) = result?;
        if self.loaded.is_none() {
            self.came = came;
        }
        Ok(Some(stepped))
    }

    fn checked_step(
        &self,
        said: Option<Said>,
        folder: &std::path::Path,
    ) -> Result<(Stepped, Option<ToLoad>), String> {
        let Some(mut said) = said else {
            return Err("the copy of the process that ran this step broke off".to_string());
        };
        // A changed input can itself make the checker refuse the job. Name it in either case.
        self.key.look()?;
        if !said.stepped.has_run {
            return Err(said.stepped.said);
        }
        if said.stepped.is_ok {
            let cannot = |why| format!("can't put the step's result in its place: {why}");
            said.stepped.file = self.folders.put_in_place(folder).map_err(cannot)?;
        }
        FROM_HELD.fetch_add(usize::from(said.was_from_held), Ordering::Relaxed);
        Ok((said.stepped, said.came))
    }

    fn clear(&self) -> Result<(), String> {
        self.folders.clear().map_err(|why| format!("can't remove the last step's result: {why}"))
    }

    /// `from_held` is whether the step's first check goes on from what is loaded.
    fn copied(&mut self, from_held: bool) -> Result<Side, String> {
        let cannot = |why: std::io::Error| format!("this process can't copy itself: {why}");
        self.count += 1;
        let folder = self.folders.for_step(self.count).map_err(cannot)?;
        let (from, to) = std::io::pipe().map_err(cannot)?;
        let Some(number) = self.sleepers.copy().map_err(cannot)? else {
            drop(from);
            if self.folders.begin(&folder).is_err() || STEP_FOLDER.set(folder).is_err() {
                exit_now(1);
            }
            return Ok(Side::Here(InACopy::begin(from_held, to)));
        };
        Ok(Side::There(Copied { number, from, folder }))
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

/// Gives the question back if this process isn't a copy.
pub(super) fn check(question: Question) -> Result<Report, Question> {
    let Some(asks) = lock(&ASKS).clone() else {
        return Err(question);
    };
    let refused = |why: &str| {
        record(&mut lock(&LAST), Stepped::not_run(why));
        Ok(Report(Err(vec![Error::without_location(why.to_string())])))
    };
    if STEP_FOLDER.get().is_none_or(|it| question.1 != it.join("output.cache"))
        || question.1.is_symlink()
    {
        return refused("a step gave antt a folder that isn't its own");
    }
    let (answers, answer) = channel();
    let ended = "the thread that has the library ended";
    if asks.send((question, answers)).is_err() {
        return refused(ended);
    }
    answer.recv().or_else(|_| refused(ended))
}

fn is_a_crates(project: &Project) -> bool {
    let asks_more = !project.computed.is_empty() || !project.described.is_empty() || !project.whole.is_empty();
    !asks_more && matches!(Leaves::of(project), Leaves::Interface(_))
}

/// The thread of a copy that has the library. The step runs on another.
struct InACopy {
    /// Whether the first check goes on from what is loaded.
    from_held: bool,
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

static OUTCOME: OnceLock<Arc<Outcome>> = OnceLock::new();

impl Outcome {
    /// The process ends here, with this as its last deed. If something goes wrong, the other one sees no whole message.
    fn send(&self, stepped: Stepped) -> ! {
        let Some(mut to) = lock(&self.to).take() else {
            // The other thread is about to end the process.
            stay()
        };
        let was_from_held = self.was_from_held.load(Ordering::Relaxed);
        let came = lock(&self.came).take();
        let was_sent = to.write_all(&Said { stepped, was_from_held, came }.into_bytes()).is_ok();
        // The other one goes on when this closes. Nothing is left to do here but to end.
        drop(to);
        exit_now(u8::from(!was_sent))
    }
}

impl InACopy {
    fn begin(from_held: bool, to: PipeWriter) -> InACopy {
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
        if OUTCOME.set(outcome.clone()).is_err() {
            exit_now(1);
        }
        InACopy { from_held, questions, outcome, asker: RefCell::new(None) }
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
        // Loading a folder before a job is known requires a lower step's checked files. Without them
        // each copy has to check its own imports, including any in the first step.
        let can_load = project.folders.is_empty() || !project.caches.is_empty();
        // Even a step with its own axioms can tell the host which imports to load
        // for the next step. Shape::of leaves the axioms out of that load.
        let tells = !self.from_held && can_load && is_a_crates(&project);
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
        if !self.from_held || !is_a_crates(&question.0) || !shape.serves(&question.0) {
            _ = asker.send(self.answer_from_nothing(question));
            self.answers_from_nothing();
        }
        let (project, cache, threads) = question;
        let begun = Run::new(project, cache, threads, stack).and_then(|mut run| {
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
            Ok(Served::OnItsOwn(why)) => {
                self.outcome.send(Stepped::not_run(format!("what this process holds can't serve this step: {why}")))
            }
            Err(refused) => Err(vec![Error::without_location(refused.to_string())]),
            Ok(Served::Checked(checked)) => {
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
}

const HASH_LENGTH: usize = 32;

impl Said {
    fn into_bytes(self) -> Vec<u8> {
        let mut bytes = vec![0; HASH_LENGTH];
        let into = &mut bytes;
        let Said { stepped, was_from_held, came } = self;
        into.extend([stepped.has_run, stepped.is_ok, was_from_held, came.is_some()].map(u8::from));
        put(into, stepped.said.as_bytes());
        let came = came.unwrap_or_default();
        put_all(into, &came.modules);
        put_all(into, &came.opened);
        put_all(into, &Vec::from_iter(came.items.iter().map(|it| it.0.clone())));
        put_all(into, &Vec::from_iter(came.items.iter().map(|it| it.1.clone())));
        put_all(into, &came.bodies);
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
        let stepped = Stepped { has_run, is_ok, said, file: String::new() };
        rest.is_empty().then_some(Said { stepped, was_from_held, came: has_come.then_some(came) })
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
    use antt_elab::session::LibraryChecked;
    use std::hash::BuildHasher;
    use std::hash::RandomState;

    struct Scratch(PathBuf);

    impl Scratch {
        fn new() -> Self {
            let id = RandomState::new().hash_one(std::process::id());
            let dir = std::env::temp_dir().join(format!("antt-held-{id:016x}"));
            std::fs::create_dir(&dir).unwrap();
            Scratch(dir)
        }
    }

    impl Drop for Scratch {
        fn drop(&mut self) {
            _ = std::fs::remove_dir_all(&self.0);
        }
    }

    fn names(it: &LibraryChecked) -> Vec<String> {
        it.modules.iter().map(|m| m.name.clone()).collect()
    }

    #[test]
    fn a_folder_can_be_loaded_before_the_job_names_its_own_library() {
        let scratch = Scratch::new();
        let root = &scratch.0;
        let logic = root.join("logic");
        let cache = root.join("cache");
        std::fs::create_dir(&logic).unwrap();
        let text = "from Prim.Native.Nat use ℕ\nabbrev pub limit : ℕ\nlimit = 1\n";
        std::fs::write(logic.join("Lib.antt"), text).unwrap();
        let folder = || {
            let mut project = Project::default();
            project.add_folder("Logic", logic.to_str().unwrap());
            project.hold_folder("Logic", "Lib.antt", format!("{text}\0").as_bytes());
            project
        };
        let mut project = folder();
        project.check_whole("Logic");
        let checked = crate::check(project, cache.to_str().unwrap(), 1);
        assert!(checked.is_accepted(), "{:?}", checked.error(0));
        let next = || {
            let mut project = folder();
            project.add_cache(cache.to_str().unwrap());
            let mut name = crate::Path::default();
            name.push("Own");
            let mut files = crate::Files::default();
            files.add("Lib.antt", "from Logic use limit\nfrom Prim.Native.Nat use ℕ\npub n : ℕ\nn = limit\n", 0);
            project.add_files(&name, files);
            project.export(&name);
            project
        };
        let (project, second) = (next(), next());
        let (first, loading, resumed) = (root.join("first"), root.join("loading"), root.join("resumed"));
        let report = report_of(move |stack| {
            let mut run = Run::new(project, first, 1, stack)?;
            run.tells_what_came = true;
            let mut held = None;
            let accepted = run.to_the_end(|attempt| {
                let it = attempt.checked.0.as_ref().unwrap();
                held = Some((it.came.clone().unwrap(), names(it), it.handed_back.clone()));
            })?;
            let (held, fresh, handed_back) = held.unwrap();
            assert!(held.modules.iter().any(|name| name == "Logic"));
            let loaded = Loaded::begin(&mut Shape::of(&second), loading, held).unwrap();
            let mut run = Run::new(second, resumed, 1, loaded.stack)?;
            let begun = run.begin().unwrap();
            let job = Job { roots: begun.roots, options: begun.options, resolver: begun.resolver };
            match loaded.check(job).unwrap() {
                Served::Checked(it) => {
                    assert!(it.accepted());
                    assert_eq!(names(&it), fresh);
                    assert_eq!(it.handed_back, handed_back);
                }
                Served::OnItsOwn(why) => panic!("{why}"),
            }
            Ok(accepted)
        });
        assert!(report.is_accepted(), "{:?}", report.error(0));
    }

    #[test]
    fn an_interface_contributes_modules_to_load_before_the_next_job() {
        let add = |project: &mut Project, name: &str, text: &str| {
            let mut path = crate::Path::default();
            path.push(name);
            let mut files = crate::Files::default();
            files.add("Lib.antt", text, 0);
            project.add_files(&path, files);
            project.export(&path);
        };
        let scratch = Scratch::new();
        let root = &scratch.0;
        let mut project = Project::default();
        add(&mut project, "Below", "from Prim.Native.Nat use ℕ\npub limit : ℕ\nlimit = 2\n");
        let below = crate::check(project, root.join("below").to_str().unwrap(), 1);
        assert!(below.is_accepted(), "{:?}", below.error(0));
        let mut project = Project::default();
        project.add_interface(below.interface());
        add(&mut project, "Own", "from Below use limit\nfrom Prim.Native.Nat use ℕ\npub n : ℕ\nn = limit\n");
        // The next job has the same lower library available but no longer imports it.
        let without_import = || {
            let mut next = Project::default();
            next.add_interface(below.interface());
            add(&mut next, "Own", "from Prim.Native.Nat use ℕ\npub n : ℕ\nn = 3\n");
            next
        };
        let (fresh, next) = (without_import(), without_import());
        let (as_root, with_progress) = (without_import(), without_import());
        let (for_export, for_part) = (without_import(), without_import());
        let cache = root.join("own");
        let (separate, loading, resumed) = (root.join("separate"), root.join("loading"), root.join("resumed"));
        let report = report_of(move |stack| {
            let mut run = Run::new(project, cache, 1, stack)?;
            run.tells_what_came = true;
            let mut held = None;
            run.to_the_end(|attempt| {
                let checked = attempt.checked.0.as_ref().unwrap();
                let modules = &checked.came.as_ref().unwrap().modules;
                assert!(modules.iter().any(|it| crate::pieces::without_pieces(it) == "Below"), "{modules:?}");
                held = checked.came.clone();
            })?;
            let held = held.unwrap();
            let resume = |project, name: &str| {
                let loaded = Loaded::begin(&mut Shape::of(&project), loading.join(name), held.clone()).unwrap();
                let mut run = Run::new(project, resumed.join(name), 1, loaded.stack).unwrap();
                let begun = run.begin().unwrap();
                let job = Job { roots: begun.roots, options: begun.options, resolver: begun.resolver };
                (loaded, job, run, begun.attempt)
            };
            // A lower module was checked as an import. A direct request for it must
            // check its axioms as a root instead. Its progress cannot be replayed either.
            let (loaded, mut job, _run, _attempt) = resume(as_root, "root");
            job.roots = vec!["Below".into()];
            assert!(matches!(loaded.check(job).unwrap(), Served::OnItsOwn(why) if why.contains("as a root")));
            let (loaded, mut job, _run, _attempt) = resume(with_progress, "progress");
            job.options.progress = Some(antt_elab::session::Progress::to(|_| {}));
            assert!(matches!(loaded.check(job).unwrap(), Served::OnItsOwn(why) if why.contains("progress")));
            // A module that enters the interface needs its own turn to prepare its parts.
            for (project, showing, name) in [(for_export, true, "export"), (for_part, false, "part")] {
                let (loaded, mut job, _run, _attempt) = resume(project, name);
                let own = job.options.carry.as_mut().unwrap();
                let modules = if showing { &mut own.shows } else { &mut own.modules };
                modules.insert("Below".into());
                match loaded.check(job).unwrap() {
                    Served::OnItsOwn(why) => assert!(why.contains("carry"), "{why}"),
                    Served::Checked(_) => panic!("used a preloaded module for {name}"),
                }
            }
            let (loaded, job, _run, _attempt) = resume(next, "unused");
            let after = match loaded.check(job).unwrap() {
                Served::Checked(checked) => checked,
                Served::OnItsOwn(why) => panic!("{why}"),
            };
            Run::new(fresh, separate, 1, stack)?.to_the_end(|attempt| {
                let checked = attempt.checked.0.as_ref().unwrap();
                assert_eq!(names(&after), names(checked));
                assert_eq!(after.handed_back, checked.handed_back);
                assert!(after.imports.get("Below").is_none() && checked.imports.get("Below").is_none());
                assert!(after.opened_for_nothing.iter().any(|it| crate::pieces::without_pieces(&it.name) == "Below"));
            })
        });
        assert!(report.is_accepted(), "{:?}", report.error(0));
    }

    #[test]
    fn losing_the_checker_cannot_give_an_answer() {
        for is_ok in [false, true] {
            let answer = Stepped { has_run: true, is_ok, said: "proof".to_string(), file: String::new() };
            let mut last = None;
            record(&mut last, answer.clone());
            assert!(last.as_ref().unwrap().has_run());
            record(&mut last, Stepped::not_run("lost"));
            record(&mut last, answer);
            let ended = last.unwrap();
            assert!(!ended.has_run());
            assert_eq!(ended.said(), "lost");
        }
    }

    /// What [`Outcome::send`] writes, and then what [`Said::read`] makes of it after `harm`.
    fn read_after(harm: impl FnOnce(&mut Vec<u8>)) -> Option<Said> {
        let stepped =
            Stepped { has_run: true, is_ok: true, said: "how it ended".to_string(), file: String::new() };
        let said = Said { stepped, was_from_held: true, came: None };
        let mut bytes = said.into_bytes();
        harm(&mut bytes);
        Said::read(&bytes)
    }

    #[test]
    fn a_report_is_read_whole_or_not_at_all() {
        let whole = read_after(|_| {});
        assert!(whole.is_some_and(|it| {
            it.was_from_held && it.came.is_none() && it.stepped.is_ok && it.stepped.said == "how it ended"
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
