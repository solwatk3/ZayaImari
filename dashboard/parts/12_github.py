# Part 12 of the dashboard server: GitHub.
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== GitHub ====================

def git_info():
    """What changed since the last save, the last save, and whether
    any saves are still waiting to go up to GitHub."""
    info = {"changes": [], "lastMessage": "", "lastWhen": "", "waiting": None, "branch": "main"}
    try:
        info["branch"] = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
        status = run(["git", "status", "--porcelain"])
        # Each line is a 1-2 letter code then the file name, e.g. "M backtest/settings.py".
        info["changes"] = [line.strip().split(None, 1)[1] for line in status.split("\n") if line.strip()]
        out = run(["git", "log", "-1", "--format=%s%n%cr"]).split("\n")
        info["lastMessage"], info["lastWhen"] = out[0], (out[1] if len(out) > 1 else "")
        info["waiting"] = int(run(["git", "rev-list", "--count", f"origin/{info['branch']}..HEAD"]))
    except (ValueError, OSError):
        pass
    return info


