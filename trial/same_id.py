"""TRIAL. same_id.py FROM FILE OUT: gives FILE the build id of AnTT's part in FROM, so that both take the same checked files."""
import os, sys
MARK = b"\x04\0\0\0\x14\0\0\0\x03\0\0\0GNU\0"
one, other = (open(it, "rb").read() for it in sys.argv[1:3])
a, b = one.index(MARK) + 16, other.index(MARK) + 16
print("build ids", one[a:a + 20].hex(), other[b:b + 20].hex())
with open(sys.argv[3], "wb") as out:
    out.write(other[:b] + one[a:a + 20] + other[b + 20:])
os.chmod(sys.argv[3], 0o755)
