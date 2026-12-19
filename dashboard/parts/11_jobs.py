# Part 11 of the dashboard server: Background jobs.
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Background jobs ====================

def start_job(title, steps, after=None, keep_going=False, cleanup=None, info=None, stoppable=False):
    """Runs a list of steps one after another in the background.
    steps: list of (label, [program, args...], folder) or
           (label, [program, args...], folder, extras) where extras may have
           "env" (extra environment values), "before" and "after" (functions
           called around that step; "after" only if the step worked).
    after: a function to call if every step worked.
    keep_going: carry on with the next step when one fails (batch runs).
    cleanup: a function that ALWAYS runs at the end, even after a failure.
    info: extra values shown on the page with the job (the batch's run list).
    stoppable: show a Stop button (backtests and checks; never git saves).
    A stopped step calls its "stopped" extra instead of "failed"."""
    global job
    with job_lock:
        if job and job["status"] == "running":
            raise ValueError("Something is already running. Wait for it to finish.")
        job = dict({"title": title, "status": "running", "log": "", "started": time.time(),
                    "stoppable": stoppable}, **(info or {}))

    def worker():
        global job, job_proc
        failed = False
        try:
            for step in steps:
                label, args, cwd = step[:3]
                extras = step[3] if len(step) > 3 else {}
                if job.get("stopRequested"):
                    break                         # Stop was pressed: skip the rest
                job["log"] += f"--- {label} ---\n"
                try:
                    if extras.get("before"):
                        extras["before"]()
                    p = job_proc = subprocess.Popen(args, cwd=cwd, env=dict(ENV, **extras.get("env", {})),
                                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    for line in p.stdout:
                        job["log"] += line
                    ok = p.wait() == 0 and not job.get("stopRequested")
                    job_proc = None
                    if ok and extras.get("after"):
                        extras["after"]()
                except Exception as e:  # a problem in this step only
                    job["log"] += f"\nError: {e}\n"
                    ok = False
                if not ok and job.get("stopRequested"):
                    job["log"] += f"\nStopped by you during '{label}'. Its results were not saved.\n"
                    if extras.get("stopped"):
                        extras["stopped"]()
                    break
                if not ok:
                    job["log"] += f"\nStopped: '{label}' did not finish.\n"
                    failed = True
                    if extras.get("failed"):
                        extras["failed"]()
                    if not keep_going:
                        break
            if not failed and after and not job.get("stopRequested"):
                after()
        except Exception as e:  # show any surprise on the page instead of crashing
            job["log"] += f"\nError: {e}\n"
            failed = True
        finally:
            if cleanup:
                try:
                    cleanup()
                except Exception as e:
                    job["log"] += f"\nError while tidying up: {e}\n"
                    failed = True
            job["status"] = "stopped" if job.get("stopRequested") else "failed" if failed else "done"
            job["ended"] = time.time()

    threading.Thread(target=worker, daemon=True).start()
    return {"message": title + " started."}


