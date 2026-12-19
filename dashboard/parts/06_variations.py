# Part 6 of the dashboard server: Variations (named sets of settings).
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Variations (named sets of settings) ====================
#
# A variation is a saved copy of every setting for one strategy, with a
# name (for example "Mentor exit test"). Picking one on the Settings tab
# writes its values into the strategy's settings file. Saved in
# dashboard/variations-<strategy>.json, which goes to GitHub.
# Variations only change settings. New RULES still need a code change.

def variations_file(st):
    """Where this strategy's variations are saved."""
    return os.path.join(DASH_DIR, f"variations-{st['key']}.json")


def read_variations(st):
    """Returns {"active": name, "list": {name: {setting: value}}}.
    The first time, it makes one variation called "Original" from the
    settings file as it is right now."""
    data = read_json(variations_file(st), None)
    if not isinstance(data, dict) or not data.get("list"):
        data = {"active": "Original", "list": {"Original": settings_snapshot(st)}}
        write_json(variations_file(st), data)
    if data.get("active") not in data["list"]:
        data["active"] = next(iter(data["list"]))     # the active one was removed by hand
    return data


def variation_differences(st, data=None):
    """Settings where the settings file no longer matches the active
    variation (for example after editing the file in VS Code)."""
    data = data or read_variations(st)
    saved = data["list"][data["active"]]
    return [k for k, v in settings_snapshot(st).items() if k in saved and saved[k] != v]


UNGROUPED = "Ungrouped"     # group shown for variations not put in any group


def variation_group(data, name):
    """The group a variation is in (UNGROUPED if none)."""
    return (data.get("groups") or {}).get(name) or UNGROUPED


def setting_label(name):
    """MAX_STOP_POINTS -> 'Max stop points'; keeps trading terms in capitals (R, EMA, VWAP, MNQ, QQQ)."""
    words = name.lower().split("_")
    caps = {"r": "R", "ema": "EMA", "vwap": "VWAP", "mnq": "MNQ", "qqq": "QQQ"}
    words = [caps.get(w, w) for w in words]
    return (words[0][:1].upper() + words[0][1:] + " " + " ".join(words[1:])).strip()


def variation_notes(data):
    """One short line per variation saying what makes it different: the
    settings where it differs from the value most variations use.
    Example: "Entry mode: retest_touch, Retest window candles: 6"."""
    lists = data["list"]
    common = {}
    for k in {k for v in lists.values() for k in v}:
        values = [json.dumps(v.get(k)) for v in lists.values() if k in v]
        common[k] = max(set(values), key=values.count)     # the value most variations use
    notes = {}
    for name, v in lists.items():
        diffs = [f"{setting_label(k)}: {v[k]}" for k in v if json.dumps(v[k]) != common.get(k)]
        notes[name] = ", ".join(diffs[:4]) + (f" (+{len(diffs) - 4} more)" if len(diffs) > 4 else "") if diffs \
            else "Uses the most common settings"
    return notes


def variations_info(st):
    """What the Settings tab needs: every name, the active one, any settings
    that drifted from it, and how they are organized (groups, archive, notes)."""
    data = read_variations(st)
    names = list(data["list"])
    groups = {n: variation_group(data, n) for n in names}
    # Every saved group, even empty ones (made with New group), in their saved order.
    order = [g for g in data.get("groupOrder", []) if g != UNGROUPED]
    order += [g for g in dict.fromkeys(groups.values()) if g not in order and g != UNGROUPED]
    if UNGROUPED in groups.values():
        order.append(UNGROUPED)                 # ungrouped always last
    return {"active": data["active"], "names": names, "differs": variation_differences(st, data),
            "groups": groups, "groupOrder": order, "archived": [n for n in data.get("archived", []) if n in data["list"]],
            "notes": variation_notes(data), "created": {n: (data.get("created") or {}).get(n, "") for n in names},
            "groupTests": group_tests(st, groups)}


OVERFIT_WARN_AT = 5     # warn when MORE than this many variations of one group ran on the same dates


def group_tests(st, groups):
    """For each group: the test dates its variations were run on most, and
    how many different variations of the group ran on those dates. The more
    you try on the same dates, the more likely the best one is just luck.
    Returns {group: {"dates": ..., "count": n, "warn": bool}}."""
    tried = {}                                     # (group, dates) -> set of variations
    for r in read_history():
        name = (r.get("variation") or "").replace(" (edited)", "")
        if r.get("strategy", "sd") == st["key"] and name in groups:
            tried.setdefault((groups[name], window_label(r)), set()).add(name)
    out = {}
    for (g, dates), names in tried.items():
        if g not in out or len(names) > out[g]["count"]:
            out[g] = {"dates": dates, "count": len(names), "warn": len(names) > OVERFIT_WARN_AT}
    return out


variation_stats_cache = {}     # (strategy, run id) -> stats, so Browse stays quick


def act_variation_stats(body):
    """Each variation's most recent run in History (from its saved trades):
    net after costs, profit factor, max drawdown, trades, win rate, when it
    ran and its test dates. None = never run (or its trades were not saved)."""
    st = get_strategy(body)
    names = list(read_variations(st)["list"])
    latest = {}
    for r in read_history():                       # oldest first, so the last match wins
        label = (r.get("variation") or "").replace(" (edited)", "")
        if r.get("strategy", "sd") == st["key"] and label in names:
            latest[label] = r
    out = {}
    for name in names:
        r = latest.get(name)
        if r is None:
            out[name] = None
            continue
        key = (st["key"], run_id(r))
        if key not in variation_stats_cache:
            folder = os.path.join(ARCHIVE_DIR, st["key"], run_id(r))
            trades = load_trades(st, folder) if os.path.isdir(folder) else pd.DataFrame()
            if trades.empty:
                variation_stats_cache[key] = None
            else:
                start = float((r.get("settings") or {}).get("STARTING_CAPITAL") or starting_capital(st))
                s_ = compare_stats(trades, start)          # all symbols together
                variation_stats_cache[key] = {k: s_[k] for k in ("net", "returnPct", "profitFactor", "drawdown", "drawdownPct", "trades", "winRate")}
        stats = variation_stats_cache[key]
        out[name] = dict(stats, when=r["when"], window=window_label(r), edited="(edited)" in (r.get("variation") or "")) if stats else None
    windows = {v["window"] for v in out.values() if v}
    return {"stats": out, "sameWindow": len(windows) <= 1}


def check_group_name(name):
    """A group name must be short plain text. Returns it trimmed."""
    name = str(name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 +_().,:&\-]{1,40}", name):
        raise ValueError("Give the group a name of up to 40 letters, numbers, spaces or + - _ ( ) . , : &")
    return name


def act_move_variation(body):
    """Puts a variation in a group (a new group is created by typing its name)."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    name = str(body.get("name", ""))
    if name not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    group = check_group_name(body.get("group"))
    data.setdefault("groups", {})
    if group == UNGROUPED:
        data["groups"].pop(name, None)
    else:
        data["groups"][name] = group
        data.setdefault("groupOrder", [])
        if group not in data["groupOrder"]:
            data["groupOrder"].append(group)   # new groups go at the end
    write_json(variations_file(st), data)
    return {"message": f"Moved \"{name}\" to the group \"{group}\"."}


def act_rename_group(body):
    """Renames a group (every variation in it follows)."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    old = str(body.get("old", ""))
    new = check_group_name(body.get("name"))
    if old == UNGROUPED:
        raise ValueError("Ungrouped is not a real group. Move variations into a named group instead.")
    groups = data.get("groups") or {}
    if old not in groups.values() and old not in data.get("groupOrder", []):
        raise ValueError("That group does not exist anymore.")
    if new != old and new in groups.values():
        raise ValueError(f"There is already a group called \"{new}\". Move the variations into it instead.")
    data["groups"] = {n: (new if g == old else g) for n, g in groups.items()}
    data["groupOrder"] = [new if g == old else g for g in data.get("groupOrder", [])]
    write_json(variations_file(st), data)
    return {"message": f"Renamed the group \"{old}\" to \"{new}\"."}


def act_create_group(body):
    """Makes a new, empty group (variations can be moved into it later)."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    name = check_group_name(body.get("name"))
    if name == UNGROUPED or name in data.get("groupOrder", []) or name in (data.get("groups") or {}).values():
        raise ValueError(f"There is already a group called \"{name}\".")
    data.setdefault("groupOrder", []).append(name)
    write_json(variations_file(st), data)
    return {"message": f"Made the group \"{name}\". Use Move on a variation to put it there."}


def act_delete_group(body):
    """Deletes a group, only when it is empty (nothing else is touched)."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    name = str(body.get("name", ""))
    if name in (data.get("groups") or {}).values():
        raise ValueError("Only empty groups can be deleted. Move its variations to another group first.")
    data["groupOrder"] = [g for g in data.get("groupOrder", []) if g != name]
    write_json(variations_file(st), data)
    return {"message": f"Deleted the empty group \"{name}\"."}


def act_archive_variation(body):
    """Hides a variation from the menu (archive) or brings it back. Nothing
    is deleted: archived variations stay in Browse under Show archived."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    name = str(body.get("name", ""))
    if name not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    archived = [n for n in data.get("archived", []) if n != name]
    if body.get("archive"):
        if name == data["active"]:
            raise ValueError("Switch to another variation before archiving this one.")
        archived.append(name)
    data["archived"] = archived
    write_json(variations_file(st), data)
    return {"message": f"{'Archived' if body.get('archive') else 'Brought back'} \"{name}\"."}


def active_variation_label(st):
    """The active variation's name for History, with "(edited)" if the
    settings file does not match it."""
    data = read_variations(st)
    return data["active"] + (" (edited)" if variation_differences(st, data) else "")


def sync_active_variation(st):
    """Copies the settings file's current values into the active variation,
    so saving settings on the page also saves them to the variation."""
    data = read_variations(st)
    data["list"][data["active"]] = settings_snapshot(st)
    write_json(variations_file(st), data)
    return data["active"]


def check_variation_name(name):
    """A variation name must be short plain text. Returns it trimmed."""
    name = str(name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 +_().,:\-]{1,40}", name):
        raise ValueError("Give the variation a name of up to 40 letters, numbers, spaces or + - _ ( ) . , :")
    return name


def job_running():
    """True while a backtest, batch run or GitHub save is running."""
    return bool(job and job["status"] == "running")


def no_changes_while_running():
    """Settings must not change while a run is using them."""
    if job_running():
        raise ValueError("A run is going. Wait for it to finish before changing settings.")


def act_choose_variation(body):
    """Makes a variation active (the Variation menu)."""
    no_changes_while_running()
    st = get_strategy(body)
    count = apply_variation(st, str(body.get("name", "")))
    return {"message": f"Switched to the variation \"{body.get('name')}\" ({count} setting(s) changed)."}


def apply_variation(st, name):
    """Writes a variation's values into the settings file and makes it the
    active one. Settings the variation does not have (added later) keep
    their value. Returns how many settings changed."""
    data = read_variations(st)
    if name not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    current = settings_snapshot(st)
    changes = {k: v for k, v in data["list"][name].items() if k in current and current[k] != v}
    if changes:
        save_settings(changes, st)
    data["active"] = name
    write_json(variations_file(st), data)
    return len(changes)


def act_save_variation_as(body):
    """Saves any unsaved edits to the settings file, then stores the result
    as a new variation and makes it the active one."""
    no_changes_while_running()
    st = get_strategy(body)
    name = check_variation_name(body.get("name"))
    data = read_variations(st)
    if name in data["list"]:
        raise ValueError(f"There is already a variation called \"{name}\". Pick another name.")
    group = check_group_name(body.get("group")) if body.get("group") else variation_group(data, data["active"])
    if body.get("changes"):
        save_settings(body["changes"], st)
    data["list"][name] = settings_snapshot(st)
    data.setdefault("created", {})[name] = datetime.now().strftime("%Y-%m-%d %H:%M")   # when it was made
    if group != UNGROUPED:
        data.setdefault("groups", {})[name] = group
        data.setdefault("groupOrder", [])
        if group not in data["groupOrder"]:
            data["groupOrder"].append(group)
    data["active"] = name
    write_json(variations_file(st), data)
    return {"message": f"Saved the variation \"{name}\" in the group \"{group}\". It is now the active one."}


def act_rename_variation(body):
    """Renames a variation, keeping its place in the menu. Past runs in
    History are renamed too, so Compare and the run list stay consistent.
    Packages already made keep the name they were made with."""
    no_changes_while_running()
    st = get_strategy(body)
    data = read_variations(st)
    old = str(body.get("old", ""))
    new = check_variation_name(body.get("name"))
    if old not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    if new == old:
        return {"message": "The name did not change."}
    if new in data["list"]:
        raise ValueError(f"There is already a variation called \"{new}\". Pick another name.")
    # Rebuild the list in the same order with the new name in the old one's place.
    data["list"] = {(new if k == old else k): v for k, v in data["list"].items()}
    if data["active"] == old:
        data["active"] = new
    if old in (data.get("groups") or {}):
        data["groups"][new] = data["groups"].pop(old)          # keeps its group
    if old in (data.get("created") or {}):
        data["created"][new] = data["created"].pop(old)        # keeps its creation date
    data["archived"] = [new if n == old else n for n in data.get("archived", [])]
    write_json(variations_file(st), data)

    # History: "old" and "old (edited)" become "new" and "new (edited)".
    runs, changed = read_history(), 0
    for r in runs:
        v = r.get("variation") or ""
        if r.get("strategy", "sd") == st["key"] and v in (old, old + " (edited)"):
            r["variation"] = new + v[len(old):]
            changed += 1
    if changed:
        tmp = HISTORY_FILE + ".tmp"          # write a copy first, then swap it in (crash-safe)
        with open(tmp, "w", encoding="utf-8") as f:
            for r in runs:
                f.write(json.dumps(r) + "\n")
        os.replace(tmp, HISTORY_FILE)
    return {"message": f"Renamed \"{old}\" to \"{new}\" ({changed} past run(s) in History updated)."}


def act_rename_strategy(body):
    """Renames a strategy on the dashboard. Only the name shown changes."""
    no_changes_while_running()
    st = get_strategy(body)
    name = str(body.get("name") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9 +_().,:&\-]{1,40}", name):
        raise ValueError("Give the strategy a name of up to 40 letters, numbers, spaces or + - _ ( ) . , : &")
    others = [strategy_name(k) for k in STRATEGIES if k != st["key"]]
    if name in others:
        raise ValueError(f"Another strategy is already called \"{name}\".")
    names = read_json(STRATEGY_NAMES_FILE, {})
    names[st["key"]] = name
    write_json(STRATEGY_NAMES_FILE, names)
    return {"message": f"Renamed the strategy to \"{name}\". Its packages still go to mentor-packages/{st['folder']}/."}


def act_delete_variation(body):
    """Deletes one variation (never the active one). The page asks first."""
    st = get_strategy(body)
    data = read_variations(st)
    name = str(body.get("name", ""))
    if name not in data["list"]:
        raise ValueError("That variation does not exist anymore.")
    if name == data["active"]:
        raise ValueError("Switch to another variation before deleting this one.")
    del data["list"][name]
    (data.get("groups") or {}).pop(name, None)
    (data.get("created") or {}).pop(name, None)
    data["archived"] = [n for n in data.get("archived", []) if n != name]
    write_json(variations_file(st), data)
    return {"message": f"Deleted the variation \"{name}\". Past runs in History are kept."}


