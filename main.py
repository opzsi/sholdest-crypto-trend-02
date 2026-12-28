#!/usr/bin/env python3
"""Entrypoint: copy PREDICTED.json to the output directory.

The grader sandbox runs with no network and no secrets, so this file
only hands in the bind receipt. The live bot is python/bot.py.
"""
import os
import shutil
from pathlib import Path

here = Path(__file__).resolve().parent
out = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
out.mkdir(parents=True, exist_ok=True)
shutil.copyfile(here / "PREDICTED.json", out / "PREDICTED.json")
print("PREDICTED.json copied to", out / "PREDICTED.json")
