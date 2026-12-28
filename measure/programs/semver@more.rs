use semver::{BuildMetadata, Comparator, Prerelease, Version, VersionReq};
fn main() {
    let vs = ["0.0.0", "1.2.3", "1.2.4-alpha.1", "1.2.4-alpha.beta", "1.2.4-9", "1.2.4", "0.3.7", "0.3.8+b.1", "0.3.8+b.10", "2.0.0-rc.1+x", "18446744073709551615.0.0", "10.20.30"];
    let rs = ["*", "1", "^1.2", "~1.2.3", "=1.2.4-alpha.1", ">=0.3, <2", ">1.2.3", "<=1.2", "0.3", "^0.0.3", "1.*", ">=1.2.4-alpha.1", "~0.3.7, !=1"];
    for a in vs {
        let v = Version::parse(a);
        println!("{a} {v:?}");
        let v = v.unwrap();
        println!("  {v} {:>20}| {:?}", v, vs.map(|b| v.cmp(&Version::parse(b).unwrap())));
        for r in rs { if let Ok(q) = VersionReq::parse(r) { print!(" {q}:{}", q.matches(&v)); } }
        println!();
    }
    for bad in ["", "1", "1.2", "1.2.3-", "01.2.3", "1.2.3-01", "1.2.3+", "a.b.c", "1.2.3.4", "99999999999999999999.0.0", "1.2.3 ", "1.2.3-ä"] { let e = Version::parse(bad).unwrap_err(); println!("{bad:?}: {e} / {e:?}"); }
    for r in rs.iter().chain(&["", ">", "1,,2", "^^1", "1.2.3.4", "> 1 || 2", "*.1", "=1.*.3"]) { match VersionReq::parse(r) { Ok(q) => println!("{r:?}: {q} {q:?}"), Err(e) => println!("{r:?}: {e}") } }
    let long = Prerelease::new("a-long-identifier.with.12345678901234567890.parts").unwrap();
    println!("{long} {} {:?} {:?}", long.len(), long.clone() == long, long.cmp(&Prerelease::EMPTY));
    println!("{:?} {:?}", BuildMetadata::new("001.x").unwrap().cmp(&BuildMetadata::new("1.x").unwrap()), Comparator::parse(">=1.2.3-rc").unwrap());
    let mut all: Vec<Version> = vs.iter().map(|v| v.parse().unwrap()).collect(); all.sort(); all.reverse();
    println!("{}", all.iter().map(|v| v.to_string()).collect::<Vec<_>>().join(" > "));
}
