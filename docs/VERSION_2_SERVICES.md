# Rattled 2.0: services

<!-- By the Rattled project. -->

**Read [the five rules](VERSION_2_RULES.md) first.** This page is a design, too. Release 0.2.0 has proved `Shop::ask` with its four clauses in a development build, with `#[total]` where 2.0 needs no mark, and `opened`, `parsed`, the loops of `read` (into a `Vec`) and `converted` to end and not to panic. **Nobody has proved `kept` yet.** No compiler has seen the rest, and the outputs are made up.

The examples use the provisional `#[uses]` notation from [Phase 12](VERSION_2.md#phase-12-answers-first). Phase 15 adds service execution and simulation. Phase 16 adds updates. The [target table](VERSION_2.md#service-and-update-evidence-by-target) distinguishes the Linux and macOS workloads and says which operations can have a verdict. The example's `quick` test measures the declared workload separately from the full service trial. The shop's reference to `spec.toml` depends on Phase 12's choice of requirements format. Revise it alongside [the specification](VERSION_2_SPEC.md) and [the examples](VERSION_2_RULES.md) before Phase 14a.

## Three rules

6. **A service is a value and a few pure functions.** `std` owns its connections, threads and files. What may panic, loop, or isn't Rattle runs as a job, in a process of its own. A slow function holds up everybody. The state, a connection's part, requests and jobs derive `Data`, which includes `Drop`.
7. **`bazel run //shop:update` puts a new version in place of the running one,** and no connection closes. It estimates the pause beforehand. More than 250 ms needs a `#[limit(pause = "2 s")]` at `main`. What doesn't fit is refused before that. If the system fails in the last moment, that is a crash: all connections close, and the state is lost, unless it's kept on disk. Then it is back within a second, if the disk works, old jobs are gone and the program is started again at once.
8. **If the type or the promises of the state, a connection or a job change, write the function from the old one to the new,** and say what it keeps. The compiler asks for both.

## A service that keeps its state

If somebody asks for such a shop, it has a `spec.toml` like the small tool's.
```rust
#[derive(Data)]                                  // plain values: no socket, lock or closure in them
pub struct Shop { stock: BTreeMap<Vec<u8>, u32> }
#[derive(Data, Default)]
pub struct Line { text: Vec<u8>, is_long: bool } // what a client has sent of a line that hasn't ended

#[derive(Data)]
pub enum Request { Look(Vec<u8>), Buy(Vec<u8>), TooLong }    // "?tea" looks, "tea" buys one
#[derive(Drop)]
pub enum Reply { Left(u32), Sold, SoldOut, TooLong }

impl Shop {
    fn opened() -> Shop {
        let mut stock = BTreeMap::new();
        stock.insert(b"tea".to_vec(), 3);
        stock.insert(b"cake".to_vec(), 1);
        Shop { stock }
    }

    fn ask(&mut self, request: Request) -> Reply
        /// Looking says how many are left, and changes nothing.
        ensures look     { (item : List ℕ) → request ≡ types.Request.Look item
                           → (result ≡ types.Reply.Left (specs.left self.old item)) × (self.new ≡ self.old) }
        /// If one is there, one is sold, and nothing else changes.
        ensures sold     { (item : List ℕ) → request ≡ types.Request.Buy item → 0 < specs.left self.old item
                           → (result ≡ types.Reply.Sold) × specs.OneLess item self.old self.new }
        /// If none is there, nothing is sold, and nothing changes.
        ensures sold_out { (item : List ℕ) → request ≡ types.Request.Buy item → specs.left self.old item ≡ 0
                           → (result ≡ types.Reply.SoldOut) × (self.new ≡ self.old) }
        /// A request that is too long is refused, and changes nothing.
        ensures too_long { request ≡ types.Request.TooLong
                           → (result ≡ types.Reply.TooLong) × (self.new ≡ self.old) }
    {
        match request {
            Request::Look(item) => Reply::Left(self.stock.get(&item).copied().unwrap_or(0)),
            Request::Buy(item) => match self.stock.get_mut(&item) {
                Some(left) if *left > 0 => { *left -= 1; Reply::Sold }
                _ => Reply::SoldOut,
            },
            Request::TooLong => Reply::TooLong,
        }
    }
}

fn parsed(line: Line) -> Request {
    if line.is_long { return Request::TooLong; }
    match line.text.strip_prefix(b"?") { Some(item) => Request::Look(item.to_vec()), None => Request::Buy(line.text) }
}

impl Service for Shop {
    type Connection = Line;  type Request = Request;  type Reply = Reply;

    fn read(line: &mut Line, bytes: &[u8], out: &mut Room<Request>) {    // each connection by itself, at most 4 KB
        for &byte in bytes {
            if byte == b'\n' { out.push(parsed(mem::take(line))); }
            else if line.text.len() < 100 { line.text.push(byte); }
            else { line.is_long = true; }
        }
    }
    fn answer(&mut self, event: Event<Request>, _now: Instant, out: &mut Outbox<Reply>) {   // one at a time
        if let Event::Asked(client, request) = event { out.send(client, self.ask(request)); }
    }
    fn write(_: &mut Line, reply: Reply, out: &mut Room<u8>) {   // each connection by itself, one reply at a time
        match reply {
            Reply::Left(count) => out.extend_from_bytes(format!("{count} left\n").as_bytes()),
            Reply::Sold => out.extend_from_bytes(b"sold\n"),
            Reply::SoldOut => out.extend_from_bytes(b"sold out\n"),
            Reply::TooLong => out.extend_from_bytes(b"too long\n"),
        }
    }
}

#[uses(Files, Net, Clock, Threads, Programs)]
fn main() -> ExitCode { service::run_kept("shop.state", ("127.0.0.1", 7000), Shop::opened()) }

/// What was sold stays sold after a crash.
#[test]
fn sold_stays_sold() {
    let mut shop = service::Trial::new(Shop::opened());
    let ann = shop.open();
    shop.send(ann, b"cake\n");
    assert_eq!(shop.received(ann), b"sold\n");
    shop.crash();                                // all connections close, and it starts from the simulated disk
    let bob = shop.open();
    shop.send(bob, b"?cake\n");
    assert_eq!(shop.received(bob), b"0 left\n");
}

/// It stays quick with a thousand clients.
#[limit(replies = "99 of 100 within 5 ms", clients = 1000, rate = "1000 a second", time = "10 s")]
#[test]
fn quick() { service::load(Shop::opened(), ["?tea\n", "tea\n"]) }      // each client sends these in turn
```
A client for which a `Room` is too small is closed. The shop records the order of its answers. Under `quick`, each reply has to be what `ask` gives in that order, so a lost or mixed-up one is a fault.
```
PROVED     ask: look, sold, sold_out, too_long. opened, ask, parsed, read, answer and write
           are safe, end and don't panic. main makes only the system calls of its names
TESTED     sold_stays_sold. No fault in 212 more runs, in which each of 31 calls failed
MEASURED   quick: not measured since this edit
NEXT       rattle-run --time quick
```

After a crash before the reply, nobody can tell the client whether the cake was sold. The guide shows numbered requests.

## The next version

It also counts what was sold. The compiler shows both types and asks for this function. Without `kept` there is no update.
```rust
#[derive(Data)]
pub struct Item { left: u32, sold: u32 }
#[derive(Data)]
pub struct Shop { stock: BTreeMap<Vec<u8>, Item> }

/// The shop of the last version, as this one keeps it.
fn converted(old: v3::Shop) -> Shop
    /// The same things are there, as many of each as before, and of none has any been sold since this version began.
    ensures kept { (item : List ℕ) → specs.found result item ≡ specs.none_sold (specs.v3.found old item) }
{
    let v3::Shop { stock: before } = old;        // each old field. `stock: _` says that you drop it on purpose
    let mut stock = BTreeMap::new();
    for (name, left) in before { stock.insert(name, Item { left, sold: 0 }); }
    Shop { stock }
}
```
Only what `kept` says is promised. If it didn't mention the number left, a sold-out shop would do.
