# First programs

<!-- Changed by the Rattled project: a wrong area, and `midpoint` is ours. -->

These are ordinary programs. The only edit is each one's first line, `#![dialect(Rust)]`. Don't regenerate `expected.txt` with the compiler that it tests.

Each gets a verdict with no contract and no proof by hand. So the verdict says only that the program is safe: it may panic, run forever or print anything. For example, `shape_report` has the textbook form of Heron's formula, which rounds the area of a triangle with the sides 2^52, 2^52 and 1 to 0. Six do end in a panic: `bowling_night`, `dungeon_crawl`, `grocery_receipt`, `matrix_product`, `meter_ring_buffer` and `weekly_timesheet`.

`midpoint` is another kind of test: the four states of the program in [the first guide](../../docs/FIRST_PROGRAM.md), and what the page says of each.
