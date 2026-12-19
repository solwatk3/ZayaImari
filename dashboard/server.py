"""
Zaya dashboard server (dashboard/server.py)

A tiny web server that runs ONLY on Sol's Mac and serves the Zaya
dashboard page (index.html) at http://127.0.0.1:4848. The page's buttons
call this server, and this server does the real work: reads backtest
results, edits backtest/settings.py, runs the backtest, keeps a run
history, and saves to GitHub.

Uses only what comes with Python, plus pandas (already in the project).
Nothing new to install.

Safety (same rules as the BookedUp dashboard):
  - Listens on 127.0.0.1 only, so no other computer can reach it.
  - Makes a new secret code every time it starts. Every button sends
    that code, so a random website open in your browser cannot press
    the buttons for you.
  - Commands run with fixed arguments (never pasted into a shell), and
    every value from the page is checked first.
  - Never pushes to GitHub unless you tick the box and confirm.
  - Stops by itself after 2 hours of no use, or with the Quit button.

Start it with the Zaya app (Spotlight), or in Terminal:
  cd ~/Claude_Projects/ZayaImari && .venv/bin/python dashboard/server.py
"""

import ast
import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pandas as pd

# ==================== The parts ====================
# The rest of the dashboard's code lives in dashboard/parts/, one file per topic,
# loaded in the order of the numbers in their names. They all share ONE set of
# names, exactly as if they were still one file, so any part can use any other
# part's functions. To find where something is defined, search the parts folder
# for "def its_name(". Errors still point at the right part file and line.
from pathlib import Path as _Path

PARTS_DIR = _Path(__file__).resolve().parent / "parts"
for _part in sorted(PARTS_DIR.glob("[0-9][0-9]_*.py")):
    exec(compile(_part.read_text(encoding="utf-8"), str(_part), "exec"), globals())

if __name__ == "__main__":
    main()
