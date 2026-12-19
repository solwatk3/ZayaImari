# Part 16 of the dashboard server: Web server.
# All parts share one set of names (server.py loads them in order), so code here can use any other part's functions.
# ==================== Web server ====================

class Handler(BaseHTTPRequestHandler):
    """Answers the page and its button calls."""

    def send(self, code, kind, body):
        """Sends a reply. body can be text or bytes."""
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def host_ok(self):
        """Only answer requests addressed to this Mac's own address. Blocks
        a trick where another website pretends to be 127.0.0.1."""
        return self.headers.get("Host", "") in (f"{HOST}:{PORT}", f"localhost:{PORT}")

    def do_GET(self):
        if not self.host_ok():
            return self.send(403, "text/plain", "Not allowed")
        path = self.path.split("?")[0]
        # The page itself (holds no secrets; the code is in the address bar).
        if path == "/":
            with open(os.path.join(DASH_DIR, "index.html"), "rb") as f:
                return self.send(200, "text/html; charset=utf-8", f.read())
        # The page's look, kept in its own file (dashboard/web/app.css).
        if path == "/app.css":
            with open(os.path.join(DASH_DIR, "web", "app.css"), "rb") as f:
                return self.send(200, "text/css; charset=utf-8", f.read())
        # The page's script: topic files in dashboard/web/js/, joined in number order
        # into ONE script, so every part can use every other part's names (same as one big file).
        if path == "/app.js":
            js_dir = os.path.join(DASH_DIR, "web", "js")
            parts = sorted(n for n in os.listdir(js_dir) if re.fullmatch(r"[0-9]{2}_[a-z0-9_]+\.js", n))
            joined = b"".join(open(os.path.join(js_dir, n), "rb").read() for n in parts)
            return self.send(200, "text/javascript; charset=utf-8", joined)
        # The saved copy of the chart tool.
        if path == "/chart.umd.js":
            with open(os.path.join(DASH_DIR, "vendor", "chart.umd.js"), "rb") as f:
                return self.send(200, "text/javascript; charset=utf-8", f.read())
        self.send(404, "text/plain", "Not found")

    def do_POST(self):
        global last_used
        if not self.host_ok():
            return self.send(403, "text/plain", "Not allowed")
        m = re.fullmatch(r"/api/([a-zA-Z]+)", self.path)
        if not m or m.group(1) not in ACTIONS:
            return self.send(404, "text/plain", "Not found")
        if self.headers.get("X-Token") != TOKEN:
            return self.send(403, "application/json",
                             json.dumps({"error": "Old or missing code. Open Zaya from Spotlight again."}))
        last_used = time.time()
        try:
            size = int(self.headers.get("Content-Length") or 0)
            # Normal button presses are small. Only the packages carry big chart images.
            if size > (PACKAGE_BODY_LIMIT if m.group(1) in ("makePackage", "makeComparePackage") else 100000):
                raise ValueError("Too much data.")
            body = json.loads(self.rfile.read(size) or b"{}")
            result = ACTIONS[m.group(1)](body)
            self.send(200, "application/json", json.dumps(result))
        except Exception as e:  # any problem goes back to the page as a red message
            self.send(400, "application/json", json.dumps({"error": str(e)}))

    def log_message(self, *args):
        """Keep the log quiet (no line for every click)."""
        pass


def open_browser(token):
    """Opens the dashboard in the default browser."""
    webbrowser.open(f"http://{HOST}:{PORT}/?t={token}")


def idle_watch():
    """Stops the server after IDLE_MINUTES with no button presses."""
    while True:
        time.sleep(60)
        if time.time() - last_used > IDLE_MINUTES * 60:
            os._exit(0)


def main():
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        # Already running: open it again with the running server's code.
        print("ALREADY RUNNING", flush=True)
        try:
            with open(TOKEN_FILE, encoding="utf-8") as f:
                open_browser(f.read().strip())
        except OSError:
            pass
        return
    # Save the code so a second start can reopen this one. Only you can read it.
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(TOKEN)
    os.chmod(TOKEN_FILE, 0o600)
    print(f"READY http://{HOST}:{PORT}", flush=True)
    threading.Thread(target=idle_watch, daemon=True).start()
    if "--no-open" not in sys.argv:
        open_browser(TOKEN)
    server.serve_forever()


