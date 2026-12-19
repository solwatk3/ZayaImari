# Part 5 of the dashboard server: settings.py (read and edit).
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== settings.py (read and edit) ====================

ASSIGN_RE = re.compile(r"^([A-Z][A-Z0-9_]*)\s*=\s*(.+)$")


def split_value(rhs):
    """Splits the right side of 'NAME = value  # note' into (value, note).
    Tries each # from left to right until the part before it is a valid
    Python value, so a # inside quotes is never mistaken for a note."""
    for i, ch in enumerate(rhs):
        if ch == "#":
            try:
                ast.literal_eval(rhs[:i].strip())
                return rhs[:i].strip(), rhs[i:].strip()
            except (ValueError, SyntaxError):
                continue
    # No note on this line.
    ast.literal_eval(rhs.strip())  # raises an error if it is not a plain value
    return rhs.strip(), ""


def read_settings(st):
    """Reads settings.py into a list of settings, each with its section,
    plain-English help (the comment lines above it), value and type."""
    with open(st["settings"], encoding="utf-8") as f:
        lines = f.read().split("\n")

    out = []
    section = ""
    comments = []
    last_help = ""      # help of the setting just above (for pairs like START/END)
    prev_was_setting = False
    for i, line in enumerate(lines):
        s = line.strip()
        # Section titles sit between two lines of dashes.
        if (s.startswith("#") and not s.startswith("# -") and 0 < i < len(lines) - 1
                and lines[i - 1].strip().startswith("# -")
                and lines[i + 1].strip().startswith("# -")):
            section = s.lstrip("# ").title()
            comments = []
            continue
        if s.startswith("# -"):
            continue
        if s.startswith("#"):
            comments.append(s.lstrip("#").strip())
            prev_was_setting = False
            continue
        if not s:
            comments = []
            prev_was_setting = False
            continue
        m = ASSIGN_RE.match(line)
        if m:
            value_text, note = split_value(m.group(2))
            value = ast.literal_eval(value_text)
            # A setting right under another one (no comment of its own)
            # shares that one's help, like START_DATE and END_DATE.
            help_text = " ".join(comments) if comments else (last_help if prev_was_setting else "")
            last_help = help_text
            prev_was_setting = True
            if note:
                help_text = (help_text + " (" + note.lstrip("# ").strip() + ")").strip()
            out.append({
                "name": m.group(1),
                "section": section,
                "help": help_text,
                "value": value,
                "type": type(value).__name__,     # bool, int, float, str, list, NoneType
                "choices": CHOICES.get(m.group(1)),
                "canBeEmpty": m.group(1) in CAN_BE_EMPTY,
            })
        comments = []
    return out


def to_python(name, new, old):
    """Checks a value from the page and turns it into Python text for
    settings.py. Raises a plain-English error if it does not fit."""
    if new is None or new == "":
        if name in CAN_BE_EMPTY:
            return "None"
        raise ValueError(f"{name} cannot be empty.")
    if name in CHOICES and new not in CHOICES[name]:
        raise ValueError(f"{name} must be one of: {', '.join(CHOICES[name])}.")
    if isinstance(old, bool):
        if not isinstance(new, bool):
            raise ValueError(f"{name} must be on or off.")
        return "True" if new else "False"
    if isinstance(old, (int, float)):
        if isinstance(new, bool) or not isinstance(new, (int, float)):
            raise ValueError(f"{name} must be a number.")
        if new < 0:
            raise ValueError(f"{name} cannot be negative.")
        return str(int(new)) if isinstance(old, int) and float(new).is_integer() else repr(float(new))
    if isinstance(old, list):
        if not isinstance(new, list) or not new:
            raise ValueError(f"{name} needs at least one symbol.")
        for sym in new:
            if not re.fullmatch(r"[A-Z]{1,6}", str(sym)):
                raise ValueError(f"'{sym}' does not look like a ticker symbol (capital letters only).")
        return "[" + ", ".join(json.dumps(sym) for sym in new) + "]"
    # Text (or a setting that is empty right now but can hold text).
    if not isinstance(new, str):
        raise ValueError(f"{name} must be text.")
    if name.endswith("_DATE") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", new):
        raise ValueError(f"{name} must look like 2021-01-01.")
    if ("TIME" in name or "WINDOW" in name) and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", new):
        raise ValueError(f"{name} must be a 24-hour time like 08:30.")
    if not re.fullmatch(r"[A-Za-z0-9_:\-. ]{1,40}", new):
        raise ValueError(f"{name} has characters that are not allowed.")
    return json.dumps(new)


def save_settings(changes, st):
    """Changes only the value part of each edited line in the settings file.
    Comments, spacing and every other line stay exactly as they were."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("Nothing to save.")
    current = {s["name"]: s["value"] for s in read_settings(st)}
    new_text = {}
    for name, value in changes.items():
        if name not in current:
            raise ValueError(f"Unknown setting: {name}")
        new_text[name] = to_python(name, value, current[name])

    with open(st["settings"], encoding="utf-8") as f:
        lines = f.read().split("\n")
    for i, line in enumerate(lines):
        m = ASSIGN_RE.match(line)
        if m and m.group(1) in new_text:
            value_text, _ = split_value(m.group(2))
            # Keep "NAME = " and everything after the value (spacing and any
            # note) exactly as written. Only the value itself is swapped.
            rest = m.group(2)[len(value_text):]
            lines[i] = line[: m.start(2)] + new_text[m.group(1)] + rest
    with open(st["settings"], "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    name = os.path.basename(st["settings"])
    return {"message": f"Saved {len(new_text)} setting(s) to {name}. Run the backtest to see the effect."}


def settings_snapshot(st):
    """Every setting's current value, for the run history."""
    return {s["name"]: s["value"] for s in read_settings(st)}


