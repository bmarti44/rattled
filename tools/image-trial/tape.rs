// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Trial only, in the elaborator's client. Both kernels stay at the checkout's sources.
//! Each answer reaches disk before the caller can act on it. Replay reconstructs the
//! independent sessions and doors and compares even the answers to refused requests.
use std::collections::BTreeMap;
use std::fs::File;
use std::io::{BufReader, Read, Write};
use std::sync::{LazyLock, Mutex};

use super::Door;

static TAPE: LazyLock<Option<Mutex<Tape>>> = LazyLock::new(|| {
    if let Some(path) = std::env::var_os("ENGINE_REPLAY") {
        assert!(std::env::var_os("ENGINE_WRITE").is_none());
        let n = std::thread::Builder::new()
            .stack_size(STACK)
            .spawn(move || replay(File::open(path).unwrap()))
            .unwrap()
            .join()
            .unwrap();
        assert!(n > 0);
        eprintln!("engine-checked {n}");
        // Never let a replay return an ordinary command's success status.
        std::process::exit(41);
    }
    let file = File::create_new(std::env::var_os("ENGINE_WRITE")?).unwrap();
    Some(Mutex::new(Tape { file, next: 0 }))
});

const STACK: usize = 3 << 30;
struct Tape {
    file: File,
    next: u64,
}

impl Tape {
    fn id(&mut self, kind: u8, parent: u64) -> u64 {
        self.next += 1;
        self.file.write_all(&[kind]).unwrap();
        self.file.write_all(&self.next.to_le_bytes()).unwrap();
        self.file.write_all(&parent.to_le_bytes()).unwrap();
        self.next
    }
}

pub(super) fn open() -> Option<u64> {
    Some(TAPE.as_ref()?.lock().unwrap().id(b'K', 0))
}

pub(super) fn connect(kernel: u64, door: antt_judge::Door) -> Box<dyn Door> {
    let id = TAPE.as_ref().unwrap().lock().unwrap().id(b'D', kernel);
    Box::new(Logged(id, door))
}

struct Logged(u64, antt_judge::Door);

#[inline(never)]
fn here() -> usize {
    std::ptr::from_ref(&0u8.wrapping_add(std::hint::black_box(1))).addr()
}

impl Door for Logged {
    fn exchange(&mut self, input: &[u8], floor: usize, answer: &mut Vec<u8>) -> bool {
        let room = if floor == 0 {
            u64::MAX
        } else {
            here().saturating_sub(floor) as u64
        };
        // Several doors share a session. Their actions and their records have to
        // be in the same order. Only the untimed recorder holds this lock.
        let mut tape = TAPE.as_ref().unwrap().lock().unwrap();
        let from = answer.len();
        let stood = self.1.exchange(input, floor, answer);
        let output = &answer[from..];
        let mut data = Vec::with_capacity(34 + input.len() + output.len());
        data.push(b'X');
        for n in [self.0, room, input.len() as u64, output.len() as u64] {
            data.extend(n.to_le_bytes());
        }
        data.push(u8::from(stood));
        data.extend_from_slice(input);
        data.extend_from_slice(output);
        tape.file.write_all(&data).unwrap();
        stood
    }
}

fn replay(file: File) -> u64 {
    let mut file = BufReader::new(file);
    let mut sessions = BTreeMap::<u64, antt_judge::Kernel>::new();
    let mut doors = BTreeMap::<u64, antt_judge::Door>::new();
    let mut seen = 0;
    let number = |f: &mut BufReader<File>| {
        let mut a = [0; 8];
        f.read_exact(&mut a).unwrap();
        u64::from_le_bytes(a)
    };
    let mut kind = [0];
    while file.read(&mut kind).unwrap() == 1 {
        let id = number(&mut file);
        let arg = number(&mut file);
        match kind[0] {
            b'K' => {
                assert_eq!(arg, 0);
                assert!(sessions.insert(id, antt_judge::Kernel::open()).is_none());
            }
            b'D' => {
                assert!(doors.insert(id, sessions[&arg].connect()).is_none());
            }
            b'X' => {
                let mut frame = vec![0; number(&mut file) as usize];
                let mut expected = vec![0; number(&mut file) as usize];
                let mut stood = [0];
                file.read_exact(&mut stood).unwrap();
                file.read_exact(&mut frame).unwrap();
                file.read_exact(&mut expected).unwrap();
                let room = arg as usize;
                let floor = if arg == u64::MAX {
                    0
                } else {
                    assert!(room < STACK - (4 << 20));
                    here() - room
                };
                let mut result = Vec::new();
                let ok = doors
                    .get_mut(&id)
                    .unwrap()
                    .exchange(&frame, floor, &mut result);
                seen += 1;
                assert!(
                    u8::from(ok) == stood[0] && result == expected,
                    "answer {seen} differs, stood {} vs {}, lengths {} vs {}, first mismatch {:?}",
                    stood[0],
                    u8::from(ok),
                    expected.len(),
                    result.len(),
                    expected.iter().zip(&result).position(|(a, b)| a != b)
                );
            }
            _ => panic!("unexpected record"),
        }
    }
    seen
}
