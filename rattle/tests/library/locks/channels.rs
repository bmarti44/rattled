// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Each end of a channel waits for the other, and for the other to go. Whoever is waited for pauses for longer than a
//! waiter spins.

use std::sync::Barrier;
use std::sync::mpsc::{RecvError, SendError, channel, sync_channel};
use std::thread;
use std::time::Duration;

fn pause() {
    thread::sleep(Duration::from_millis(20));
}

fn message() {
    let ((sender, receiver), end) = (channel(), Barrier::new(2));
    thread::scope(|scope| {
        scope.spawn(|| {
            pause();
            sender.send(1).unwrap();
            end.wait();
        });
        assert_eq!(receiver.recv(), Ok(1));
        end.wait();
    });
}

/// Once the second message is in the receiver's batch, the sender sleeps until the receiver has taken that one, and
/// another piece of code wakes it.
fn room() {
    let (sender, receiver) = sync_channel(1);
    thread::scope(|scope| {
        scope.spawn(|| (1..5).for_each(|number| sender.send(number).unwrap()));
        for number in 1..5 {
            pause();
            assert_eq!(receiver.recv(), Ok(number));
        }
    });
}

fn no_sender() {
    let ((sender, receiver), end) = (channel::<u32>(), Barrier::new(2));
    thread::scope(|scope| {
        scope.spawn(|| {
            pause();
            drop(sender);
            end.wait();
        });
        assert_eq!(receiver.recv(), Err(RecvError));
        end.wait();
    });
}

fn no_receiver() {
    let ((sender, receiver), end) = (sync_channel(0), Barrier::new(3));
    thread::scope(|scope| {
        for _ in 0..2 {
            scope.spawn(|| {
                assert_eq!(sender.send(1), Err(SendError(1)));
                end.wait();
            });
        }
        pause();
        drop(receiver);
        end.wait();
    });
}

fn main() {
    message();
    room();
    no_sender();
    no_receiver();
}
