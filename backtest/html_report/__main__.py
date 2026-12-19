"""Command line:
    python3 -m html_report --version          prints the version
    python3 -m html_report --check file.html  checks a finished report"""
import sys

from . import __doc__ as how_to
from ._version import __version__
from .check import check

if len(sys.argv) > 1 and sys.argv[1] == "--version":
    print(__version__)
elif len(sys.argv) > 2 and sys.argv[1] == "--check":
    sys.exit(0 if check(sys.argv[2])[0] else 1)
else:
    print(how_to)
