# Part 14 of the dashboard server: Mentor reports.
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Mentor reports ====================
#
# Every report folder in mentor-packages/ that has a PDF, newest first, with
# a one-line headline from dashboard/reports.json (folder name -> headline).
# Covers results that are not dashboard runs (sizing, pauses, ladder,
# breakdowns), so everything tested can be found in one place.

REPORTS_FILE = os.path.join(DASH_DIR, "reports.json")


def list_reports():
    """[{group, folder, date, title, headline, pdf}] newest first."""
    notes = read_json(REPORTS_FILE, {})
    out = []
    if not os.path.isdir(PACKAGES_DIR):
        return out
    for group in sorted(os.listdir(PACKAGES_DIR)):
        gdir = os.path.join(PACKAGES_DIR, group)
        if not os.path.isdir(gdir):
            continue
        for folder in os.listdir(gdir):
            fdir = os.path.join(gdir, folder)
            if not os.path.isdir(fdir):
                continue
            pdfs = sorted(f for f in os.listdir(fdir) if f.lower().endswith(".pdf"))
            if not pdfs:
                continue
            # Prefer the PDF named like the folder (the main report).
            pdf = folder + ".pdf" if folder + ".pdf" in pdfs else pdfs[0]
            m = re.match(r"(\d{4}-\d{2}-\d{2})\s+(.*)", folder)
            out.append({"group": group, "folder": folder, "date": m.group(1) if m else "",
                        "title": m.group(2) if m else folder, "headline": notes.get(folder, ""),
                        "pdf": group + "/" + folder + "/" + pdf})
    out.sort(key=lambda r: (r["date"], r["folder"]), reverse=True)
    return out


def act_reports(body):
    """The Reports tab list."""
    return {"reports": list_reports()}


def act_open_report(body):
    """Opens one report's PDF. Only PDFs in the list can be opened."""
    want = str(body.get("pdf", ""))
    if want not in {r["pdf"] for r in list_reports()}:
        raise ValueError("That report is not on this Mac anymore.")
    run(["open", os.path.join(PACKAGES_DIR, want)])
    return {"message": "Opened."}


