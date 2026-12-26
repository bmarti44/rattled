#!/usr/bin/env python3
"""Throwaway: compares the machine code that two compilers make, by compare.sh."""

import subprocess
import sys
from pathlib import Path

sys.exit(subprocess.run([Path(__file__).with_name("compare.sh")]).returncode)
