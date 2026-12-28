use scopeguard::{defer, guard, ScopeGuard};
use std::cell::RefCell;
fn main() {
    let log = RefCell::new(Vec::new());
    {
        defer! { log.borrow_mut().push("first out last".to_string()); }
        let mut g = guard(vec![1, 2], |v| log.borrow_mut().push(format!("{v:?}")));
        g.push(3);
        let h = guard(5, |n| log.borrow_mut().push(format!("never {n}")));
        let n = ScopeGuard::into_inner(h);
        log.borrow_mut().push(format!("kept {n} {}", g.len()));
        let _o = scopeguard::guard_on_success((), |_| log.borrow_mut().push("ok".into()));
        let _u = scopeguard::guard_on_unwind((), |_| log.borrow_mut().push("unwound".into()));
        println!("{g:?}");
    }
    println!("{:?}", log.borrow());
}
