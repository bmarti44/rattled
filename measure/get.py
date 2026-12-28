"""Downloads the pinned libraries from crates.io, checks each SHA-256, and unpacks them whole into the folder crates/."""
import concurrent.futures as cf, hashlib, io, json, pathlib, re, sys, tarfile, time, urllib.request as u
HERE = pathlib.Path(__file__).resolve().parent
OUT = pathlib.Path(sys.argv[1])
def get(c):
    n, v = c["name"], c["version"]
    assert re.fullmatch(r"[A-Za-z0-9_-]+", n) and re.fullmatch(r"[0-9A-Za-z.+-]+", v)
    if (OUT / f"{n}-{v}").exists(): return
    for k in range(5):
        try:
            blob = u.urlopen(u.Request(f"https://static.crates.io/crates/{n}/{n}-{v}.crate", headers={"User-Agent": "does-it-work-on-rattle"}), timeout=60).read(); break
        except Exception as e:
            err = e; time.sleep(2 + 3 * k)
    else: raise err
    assert hashlib.sha256(blob).hexdigest() == c["sha256"], f"checksum: {n}"
    tar = tarfile.open(fileobj=io.BytesIO(blob))
    for m in tar:
        p = pathlib.PurePosixPath(m.name)
        if m.isfile() and not p.is_absolute() and ".." not in p.parts and p.parts[0] == f"{n}-{v}":
            f = OUT / p; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(tar.extractfile(m).read())
all_ = json.load(open(HERE / "crates.json")) + json.load(open(HERE / "extra.json"))
with cf.ThreadPoolExecutor(3) as ex: list(ex.map(get, all_))
print(len(all_), "libraries ready")
