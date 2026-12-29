"""stamp.py FILE: copies its input, and writes it to FILE too, with the time before each line."""
import sys, time

with open(sys.argv[1], "a", buffering=1) as out:
    for line in sys.stdin:
        out.write(f"{time.time():.3f} {line}")
        sys.stdout.write(line)
        sys.stdout.flush()
