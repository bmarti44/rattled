# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""In a private control copy, reuse CLI clocks for more detail. Never used to check the change."""
from pathlib import Path
import sys

root = Path(sys.argv[1]) / 'rattle/compiler'
src = root / 'proving/prover/src'
clock = root / 'cli/rattle/src/proofs/times.rt'
(src / 'trace.rt').write_text(clock.read_text())
lib = src / 'lib.rt'
lib.write_text(lib.read_text().replace('mod theorem;', 'mod theorem;\nmod trace;', 1))


def before(file, points):
    p = src / (file+'.rt')
    s = p.read_text()
    for anchor, part in points:
        assert s.count(anchor) == 1, anchor
        indent = ' '*(len(anchor)-len(anchor.lstrip()))
        stmt = ('let mut clock = crate::trace::Times::start('+part[1:]+');'
                if part.startswith('=') else 'clock.took("probe.'+part+'");')
        s = s.replace(anchor, indent+stmt+'\n'+anchor)
    p.write_text(s)


before('contracts', [
    ('        self.check_library_names(&specs)?;', '=krate'),
    ('        check_coverage(&resolved, below)?;', 'owners'),
    ('        let hidden = returned::Hidden::reveal', 'coverage'),
    ('        let (headers, mut stated, mut validation) = headers::state(', 'reveal_solve'),
    ('        check_names(&mut stated.contracts)?;', 'headers'),
    ('        let mut private = split(krate,', 'names_close'),
    ('        parallel::drop_all(pool, private.definitions', 'split_laws'),
    ('        let fingerprints = fingerprints_of(', 'free_scalars'),
    ('        let layouts = header_declarations(', 'fingerprints'),
    ('        let written = owed::Written::new(specs);', 'mir_headers'),
    ('        let mut project = self.project_over(', 'debts'),
    ('        let library = self.library.as_slice();', 'project_mir_values'),
    ('        let mut definitions = Vec::new();', 'pass_on'),
    ('        let mut hiding = hiding_of(below);', 'list_definitions'),
    ('        written.add_to(&mut project,', 'hiding'),
    ('        let mut is_closed = true;', 'written'),
    ('        let interface = self', 'descriptions'),
    ('        let private_fields = own_types::private_fields', 'check_and_export'),
    ('        Ok((\n            checked,', 'collect'),
])
before('headers', [
    ('    crate::contracts::owed::check_spec_paths(specs)?;', '=source.name'),
    ('    let (mut summaries, mut unstated) = load(', 'h_settle'),
    ('    constants::integers::find(', 'h_load'),
    ('    close(&mut definitions)?;', 'h_constants'),
    ('    let (items, earlier) = close_first(&definitions)?;', 'h_close'),
    ('    let mut own = located(', 'h_items'),
    ('    let mut stated = statements::state_crate(', 'h_locate'),
    ('    crate::contracts::owed::check_listed_paths', 'h_state'),
    ('    let mut validation = validate(', 'h_filter'),
    ('    drop(own);', 'h_validate'),
    ('    let mut headers = Headers {', 'h_bind'),
    ('    Ok((headers, stated, validation))', 'h_rest'),
])
before('headers/validating', [
    ('    let (mut ids, mut items) = (Vec::new(), Vec::new());', '=krate'),
    ('    let (mut all, debugs) =', 'v_choices'),
    ('    lookalikes.add_items(&all, summaries);', 'v_written'),
    ('    let mut plain_traits = BTreeSet::new();', 'v_lookalikes'),
    ('    let Described {', 'v_traits'),
    ('    let mut errors: Vec<Error> = skipped', 'v_describe'),
    ('    let proofs = pool.map(', 'v_claims'),
    ('    let checked = claims.iter().map', 'v_terms'),
])

src = root / 'proving/statements/src'
(src / 'trace.rt').write_text(clock.read_text())
lib = src / 'lib.rt'
lib.write_text(lib.read_text().replace('mod stating;', 'mod stating;\nmod trace;', 1))
before('stating', [
    ('    summarize(all, marks, summaries, pool);', '=krate'),
    ('    data::debugs::note_shown(all, summaries);', 's_summarize'),
    ('        let mut needed = uses::infer(', 's_drops'),
    ("    let items: Vec<ItemRef<'a>> = all.iter().map", 's_uses'),
    ('    data::unvarying::find_unvarying(all, summaries);', 's_rules'),
    ('    state_items(krate, written, marks, reading_ends, summaries, pool)', 's_readers'),
    ('    let (mut descriptions, mut errors) = (BTreeMap::new(), Vec::new());', '=krate'),
    ('    parts::state_all(summaries, &*all, &descriptions, &mut stated, pool);', 's_setup'),
    ('    for located in all {\n        let written = Written::new(summaries, *located);', 's_parts'),
    ('    stated\n}\n\nfn summarize(', 's_markers'),
])

# Take control code from the previous signed version. Only namespace changes, the
# selector and diagnostic clocks belong to this private compiler.
old = root.parents[1] / 'previous'
src = root / 'proving/prover/src'


def replace(file, a, b):
    p = src / (file+'.rt')
    text = p.read_text()
    assert text.count(a) == 1, a
    p.write_text(text.replace(a, b))


with (src / 'trace.rt').open('a') as f:
    f.write('''
#[never_panics]
#[unconfined]
pub(super) fn previous() -> bool {
    matches!(std::env::var_bytes(b"STEPS_ARM"), Some(value) if value == "old".as_bytes())
}
''')
# The original needs its own owner map, and uses the same two unmodified checks.
owners = (old/'proving/prover/src/verdict/owners.rt').read_text()
body = owners[owners.index('#[never_panics]'):owners.index('/// Outside the library')]
body += owners[owners.index('#[derive(Drop)]'):]
with (src / 'verdict/owners.rt').open('a') as f:
    f.write('\n' + body.replace('Owners', 'EarlierOwners').replace('check_crate(', 'check_before('))
replace('verdict/owners', 'use std::collections::{BTreeSet, HashMap};',
        'use std::collections::{BTreeMap, BTreeSet, HashMap};')
replace('contracts', '        owners::check_crate(&resolved, from_bodies, below)?;', '''        if crate::trace::previous() {
            clock.took("probe.old");
            owners::check_before(&resolved, from_bodies, below)?;
        } else {
            clock.took("probe.new");
            owners::check_crate(&resolved, from_bodies, below)?;
        }''')
replace('theorem', '    owners::check_crate(definitions, whole, known)?;', '''    if crate::trace::previous() {
        owners::check_before(definitions, whole, known)?;
    } else {
        owners::check_crate(definitions, whole, known)?;
    }''')
replace('headers/validating', '''    let bounds = pool.map(
        &items,
        |item|
            panics_only_if { ⊥ }
        { (*item, validation::bounds(*item, summaries)) },
    );
    let (choices, faults) = validation::choices_for(bounds, summaries);''',
        '''    let (choices, faults) = if crate::trace::previous() {
        validation::choices_before(&items, summaries)
    } else {
        let bounds = pool.map(
            &items,
            |item|
                panics_only_if { ⊥ }
            { (*item, validation::bounds(*item, summaries)) },
        );
        validation::choices_for(bounds, summaries)
    };''')
src = root / 'proving/validation/src'
lib = (old/'proving/validation/src/lib.rt').read_text()
body = lib[lib.index('pub fn choices_for('):lib.index('fn add_ghosts(')]
with (src / 'lib.rt').open('a') as f:
    f.write('\n' + body.replace('choices_for(', 'choices_before(').replace('add_choices(', 'add_before('))
for name in ['dangling_lifetimes', 'idle_bounds']:
    replace('functions', '\nfn '+name+'(', '\npub fn '+name+'(')

# Old and current contracts pass on exactly the same types, in the same private module.
src = root / 'proving/prover/src'
earlier = (old/'proving/prover/src/contracts/passing.rt').read_text()
body = earlier[earlier.index('pub(crate) fn pass_on('):earlier.index('impl Contracts {')]
for name in ['pass_on', 'reached', 'with_used', 'add_mentions']:
    body = body.replace(name + '(', name + '_before(')
with (src/'contracts/passing.rt').open('a') as f:
    f.write('\n' + body)
call = 'passing::pass_on(&mut project, &headers, &declarations, below, library, pool)'
replace('contracts', call, '''if crate::trace::previous() {
            ''' + call.replace('pass_on(', 'pass_on_before(') + '''
        } else {
            ''' + call + '''
        }''')

# Exercise the old idle-bounds entry in every caller, including constraints_of.
src = root / 'proving/statements/src'
body = (old/'proving/statements/src/functions/idle_bounds.rt').read_text()
body = body[body.index('pub fn idle_bounds'):].split('\n}')[0] + '\n}\n'
with (src/'functions/idle_bounds.rt').open('a') as f:
    f.write('\n'+body.replace('pub fn idle_bounds', 'fn idle_before'))
replace('functions/idle_bounds','    if !may_have_idle_bounds(terms.item) {', '''    if matches!(std::env::var_bytes(b"STEPS_ARM"), Some(it) if it == "old".as_bytes()) {
        return idle_before(terms);
    }
    if !may_have_idle_bounds(terms.item) {''')

# Preserve both PackedFunction implementations including the original Vec and the current Arc,
# their byte checks, constructors, reads, comparisons, clone and codec. One variant per process.
src = root / 'mir/src'
p = src/'packed.rt'
text = p.read_text()
a = '#[derive(Drop)]\npub struct PackedFunction'
b = '#[derive(Drop)]\npub struct PackedDeclaration'
def implementation(s, name):
    return s[s.index(a):s.index(b)].replace('PackedFunction',name).replace('format_of_'+name,'format_of_PackedFunction')

left = implementation((old/'mir/src/packed.rt').read_text(), 'PreviousFunction')
right = implementation(text, 'CurrentFunction')
p.write_text(text[:text.index(a)] + left + right + '''
#[derive(Drop, Clone)]
pub enum PackedFunction {
    Earlier(PreviousFunction),
    Current(CurrentFunction),
}

fn previous() -> bool {
    matches!(std::env::var_bytes(b"STEPS_ARM"), Some(value) if value == "old".as_bytes())
}

impl PackedFunction {
    pub fn new(function: &Function<'_>) -> Self {
        if previous() {
            Self::Earlier(PreviousFunction::new(function))
        } else {
            Self::Current(CurrentFunction::new(function))
        }
    }

    pub fn restarted(function: &Function<'_>, body: &Body<'_>) -> Self {
        if previous() {
            Self::Earlier(PreviousFunction::restarted(function, body))
        } else {
            Self::Current(CurrentFunction::restarted(function, body))
        }
    }

    pub(crate) fn checked(bytes: &[u8]) -> Option<Self> {
        if previous() {
            Some(Self::Earlier(PreviousFunction::checked(bytes)?))
        } else {
            Some(Self::Current(CurrentFunction::checked(bytes)?))
        }
    }

    pub fn get(&self) -> Function<'_> {
        match self {
            Self::Earlier(it) => it.get(),
            Self::Current(it) => it.get(),
        }
    }

    pub fn is_same(&self, other: &Self) -> bool {
        match (self, other) {
            (Self::Earlier(a), Self::Earlier(b)) => a.is_same(b),
            (Self::Current(a), Self::Current(b)) => a.is_same(b),
            _ => panic!("inconsistent trial arms"),
        }
    }
}

impl Encode for PackedFunction {
    fn encode(&self, out: &mut Encoder) {
        match self {
            Self::Earlier(it) => it.encode(out),
            Self::Current(it) => it.encode(out),
        }
    }

    fn decode(input: &mut Decoder<'_>) -> Result<Self, DecodeError> {
        if previous() {
            Ok(Self::Earlier(PreviousFunction::decode(input)?))
        } else {
            Ok(Self::Current(CurrentFunction::decode(input)?))
        }
    }
}

''' + text[text.index(b):])

# Retain the two links and the changed lifetimes on both paths.
src = root / 'cli/rattle/src'
body = (old/'cli/rattle/src/build/whole.rt').read_text()
body = body[body.index('pub fn write_executable('):].split('\n}')[0] + '\n}\n'
with (src/'build/whole.rt').open('a') as f:
    f.write('\n'+body.replace('write_executable(', 'write_before(', 1))
replace('build','            whole::write_executable(arguments, build.bodies, pool)?;', '''
            if matches!(std::env::var_bytes(b"STEPS_ARM"), Some(it) if it == "old".as_bytes()) {
                whole::write_before(arguments, &build.bodies, pool)?;
            } else {
                whole::write_executable(arguments, build.bodies, pool)?;
            }''')
body = (old/'cli/rattle/src/proofs.rt').read_text()
body = body[body.index('pub fn logic('):].split('\n}')[0] + '\n}\n'
with (src/'proofs.rt').open('a') as f:
    f.write('\n'+body.replace('pub fn logic(', 'fn logic_before(', 1))
replace('proofs', '    let mut times = Times::start(arguments.crate_name);\n    let ((known, files), list)', '''    if matches!(std::env::var_bytes(b"STEPS_ARM"), Some(it) if it == "old".as_bytes()) {
        return logic_before(arguments);
    }
    let mut times = Times::start(arguments.crate_name);
    let ((known, files), list)''')

# The image gets its own copy of the selector. Report each selected implementation once per PID.
rust = root/'antt-facade/src'
with (rust/'lib.rs').open('a') as f:
    f.write('''
fn steps_old(which: &'static str, once: &std::sync::OnceLock<bool>) -> bool {
    *once.get_or_init(|| {
        let old = match std::env::var("STEPS_ARM").as_deref() {
            Ok("old") => true,
            Ok("new") | Err(_) => false,
            Ok(_) => panic!("invalid diagnostic selector"),
        };
        eprintln!("steps-facade-v1 {} {}", which, if old { "old" } else { "new" });
        old
    })
}
''')

def swap(s, a, b):
    assert s.count(a)==1, a
    return s.replace(a, b)

def method(s, signature):
    return s[s.index(signature):].split('\n    }')[0] + '\n    }'

def select(part):
    return ('        static OLD: std::sync::OnceLock<bool> = std::sync::OnceLock::new();\n'
            '        if crate::steps_old("'+part+'", &OLD) {')

for file, function, args, label in [
    ('floors.rs', 'encode', '', 'write-levels'),
    ('floors.rs', 'decode', 'text', 'read-levels'),
    ('interface.rs','read','bytes, expected','read-header'),
    ('pieces/homes.rs','encode','keeps','write-layers'),
]:
    p = rust/file
    text = p.read_text()
    sig = '    pub(crate) fn '+function+'('
    a = method((old/'antt-facade/src'/file).read_text(), sig)
    b = method(text, sig)
    head, body = b.split(' {\n', 1)
    caller = 'self.' if '&self' in head else 'Self::'
    switch = select(label)+'\n            return '+caller+function+'_before('+args+');\n        }\n'
    p.write_text(swap(text,b,head+' {\n'+switch+body+'\n\n'+a.replace(sig, '    fn '+function+'_before(')))

# Keep the old Vec and new OnceLock. The representation is selected when each Listed is made.
p = rust/'pieces/homes.rs'
s = p.read_text()
earlier = (old/'antt-facade/src/pieces/homes.rs').read_text()
s = swap(s,'    starts: OnceLock<Vec<usize>>,','    starts: TrialStarts,')
s = swap(s,'impl Listed {','''enum TrialStarts {
    Earlier(Vec<usize>),
    Current(OnceLock<Vec<usize>>),
}

impl Listed {''')
sig = '    fn of_lines('
old_lines = method(earlier,sig).split(' {\n',1)[1].split('        Listed {')[0]
s = swap(s,'            starts: OnceLock::new(),','            starts: TrialStarts::Current(OnceLock::new()),')
s = swap(s,'        Listed {\n            modules,',select('read-layers')+'\n'+old_lines+'''
            return Listed { modules, lines, starts: TrialStarts::Earlier(starts), table };
        }
        Listed {
            modules,''')
s = swap(s,'        self.starts.get_or_init(|| {','''        let starts = match &self.starts {
            TrialStarts::Earlier(v) => return v,
            TrialStarts::Current(v) => v,
        };
        starts.get_or_init(|| {''')
# Keep the upstream tests type-correct for the current arm.
s = swap(s,'impl Listed {','''#[cfg(test)]
impl TrialStarts {
    fn get(&self) -> Option<&Vec<usize>> {
        match self {
            TrialStarts::Current(v) => v.get(),
            TrialStarts::Earlier(v) => Some(v),
        }
    }
}

impl Listed {''')
p.write_text(s)

# Sample an actual packed function during whole-program code generation.
src = root / 'cli/rattle/src'
replace('build/whole', 'use crate::{config, proved};', '''use crate::{config, proved};
use std::io::{self, Write};''')
replace('build/whole', '        functions.push(Named::new(it.id, it.name.clone(), source.function.clone()));', '''        if functions.is_empty() {
            let label = match &source.function {
                mir::PackedFunction::Earlier(_) => "steps-packed-v1 old\\n",
                mir::PackedFunction::Current(_) => "steps-packed-v1 new\\n",
            };
            let _ = io::stderr().write_all(label.as_bytes());
        }
        functions.push(Named::new(it.id, it.name.clone(), source.function.clone()));''')
