// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! What a process learns of its copy: all that it sent, and whether it ended well.

#[cfg(not(target_os = "linux"))]
fn main() {
    println!("this system makes no copies of a process");
}

#[cfg(target_os = "linux")]
fn main() {
    use std::io::Write;
    use std::time::Duration;

    use antt_process_sys::copies::{Sleepers, own_thread, read_all, wait_for};
    use antt_process_sys::exit_now;

    const REPORT: &[u8] = &[7; 300_000];
    const STUCK: Duration = Duration::from_secs(3);

    /// What a copy does, given the end that it writes to.
    type Does = fn(std::io::PipeWriter);

    let nobody = Sleepers::new(&[]).expect("nobody has to sleep");
    let ask = |does: Does| {
        let (mut from, to) = std::io::pipe().expect("a pipe");
        let Some(copy) = nobody.copy().expect("a copy") else {
            drop(from);
            does(to);
            exit_now(0)
        };
        drop(to);
        let sent = read_all(&mut from, copy, STUCK).ok();
        (sent, wait_for(copy))
    };
    let sends = |mut to: std::io::PipeWriter| to.write_all(REPORT).expect("room");
    assert_eq!(ask(sends), (Some(REPORT.to_vec()), true));
    let fails_after_all = |mut to: std::io::PipeWriter| {
        to.write_all(REPORT).expect("room");
        exit_now(1)
    };
    assert_eq!(ask(fails_after_all), (Some(REPORT.to_vec()), false));
    let ends_within = |mut to: std::io::PipeWriter| {
        to.write_all(&REPORT[..100_000]).expect("room");
        exit_now(1)
    };
    assert_eq!(ask(ends_within), (Some(REPORT[..100_000].to_vec()), false));
    let sleeps = |_to: std::io::PipeWriter| std::thread::sleep(Duration::from_secs(3600));
    assert_eq!(ask(sleeps), (None, false));
    // It sends nothing for longer than that, but it works.
    let works = |mut to: std::io::PipeWriter| {
        let began = std::time::Instant::now();
        while began.elapsed() < STUCK * 2 {
            std::hint::black_box(0);
        }
        to.write_all(REPORT).expect("room");
    };
    assert_eq!(ask(works), (Some(REPORT.to_vec()), true));
    assert_eq!(ask(sends), (Some(REPORT.to_vec()), true));
    let says_what_it_has = |mut to: std::io::PipeWriter| {
        for number in 0..2 {
            let is = std::fs::read_link(format!("/proc/self/fd/{number}")).expect("it is open");
            to.write_all(is.as_os_str().as_encoded_bytes())
                .expect("room");
        }
    };
    assert_eq!(
        ask(says_what_it_has),
        (Some(b"/dev/null/dev/null".to_vec()), true)
    );

    // A thread that nobody named, one that has moved on, and one that works.
    let (says, hears) = std::sync::mpsc::channel::<()>();
    let (tells, told) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        tells.send(own_thread()).expect("it listens");
        _ = hears.recv();
        loop {
            std::thread::park();
        }
    });
    let number = told.recv().expect("its number");
    assert!(nobody.copy().is_err());
    let one = Sleepers::new(&[number]).expect("it sleeps");
    let Some(copy) = one.copy().expect("a copy") else {
        exit_now(0)
    };
    assert!(wait_for(copy));
    says.send(()).expect("it listens");
    std::thread::sleep(Duration::from_millis(100));
    assert!(one.copy().is_err());
    assert!(Sleepers::new(&[own_thread()]).is_err());
    println!("copies: ok");
}
