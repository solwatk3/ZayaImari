# Part 2 of the dashboard server: Small helpers.
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Small helpers ====================

def run(args, cwd=PROJECT_DIR):
    """Runs a program with fixed arguments and returns its output.
    Raises an error with the program's own message if it fails."""
    p = subprocess.run(args, cwd=cwd, env=ENV, capture_output=True, text=True, timeout=120)
    out = (p.stdout + p.stderr).strip()
    if p.returncode != 0:
        raise ValueError(out or "Command failed: " + " ".join(args))
    return out


def read_json(path, default):
    """Reads a JSON file, or returns default if it is missing or broken."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    """Writes data to a JSON file, nicely spaced so git diffs are readable."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


