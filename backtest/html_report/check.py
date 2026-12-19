"""check(): tests a finished report file and prints one line per check."""
import re
from pathlib import Path

from .helpers import _esc


def check(path, max_mb=15, expect=None, quiet=False):
    """Checks a finished report file and prints one line per check.
    expect: optional list of bits of text (like "-37.6R") that must appear.
    Returns (all_passed, [(label, passed, detail), ...])."""
    p = Path(path).expanduser()
    results = []
    if not p.exists():
        results.append(("file exists", False, str(p)))
    else:
        page = p.read_text(encoding="utf-8")
        mb = p.stat().st_size / 1_000_000
        results.append(("file size", mb <= max_mb, f"{mb:.1f} MB (limit {max_mb} MB)"))
        outside = re.findall(r'(?:src|href)\s*=\s*"(https?://[^"]+)"', page)
        results.append(("works offline (nothing loaded from the internet)", not outside, ", ".join(outside[:3])))
        imgs = re.findall(r'<img [^>]*src="([^"]{0,30})', page)
        loose = [s for s in imgs if not s.startswith("data:")]
        results.append(("pictures built in", not loose, f"{len(imgs)} pictures"))
        n_sec = len(re.findall(r"<section id=", page))
        results.append(("has sections", n_sec > 0, f"{n_sec} sections"))
        results.append(("iPad ready (viewport tag)", 'name="viewport"' in page, ""))
        for bit in expect or []:
            results.append((f"shows {bit}", _esc(bit) in page, ""))
    ok = all(r[1] for r in results)
    if not quiet:
        for label, good, detail in results:
            print(("PASS " if good else "FAIL ") + label + (f" ({detail})" if detail else ""))
        print(f"{sum(r[1] for r in results)} of {len(results)} checks passed")
    return ok, results
