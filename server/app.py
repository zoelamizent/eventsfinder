"""HTTP server for Ami Events Finder (Python standard library only, plus anthropic for Claude).

Run:  python -m server.app            (http://localhost:8050)
      python -m server.app --lan      (also reachable from phones on the same Wi-Fi)
"""
import argparse, concurrent.futures as cf, json, mimetypes, os, re, socket, sys, threading, time, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from . import VERSION, config, safety, sources, store, ai

MAX_BODY = 64 * 1024
_hits, _hits_lock = {}, threading.Lock()


def limited(ip, bucket, per_min):
    now = time.time()
    with _hits_lock:
        q = [t for t in _hits.get((ip, bucket), []) if now - t < 60]
        q.append(now)
        _hits[(ip, bucket)] = q
        return len(q) > per_min


def status():
    return {"version": VERSION, "desktop": config.DESKTOP, "model": config.MODEL,
            "sources": {"sample": True, "claude": bool(config.key("claude")),
                        "ticketmaster": bool(config.key("ticketmaster")), "confstech": config.OPEN_DATA}}


def live_search(body):
    trace = []
    topic = str(body.get("topic") or "")[:80]
    verdict = safety.check(topic)
    trace.append({"step": "Checked the topic is allowed", "detail": "Word list: OK" if verdict["allowed"] else f"Blocked: {verdict['term']}"})
    if not verdict["allowed"]:
        return {"blocked": True, "message": verdict["message"], "events": [], "trace": trace}
    if topic and config.key("claude"):
        v2 = ai.classify_topic(topic)
        trace.append({"step": "Second topic check by Claude", "detail": "OK" if v2.get("allowed") else "Blocked: " + v2.get("reason", "")})
        if not v2.get("allowed"):
            return {"blocked": True, "message": safety.RULES["message"], "events": [], "trace": trace}
    place = sources.resolve_place(body.get("place"), trace)
    if place.get("error"):
        return {"error": place["error"], "events": [], "trace": trace}
    place["includeOnline"] = bool(body.get("includeOnline"))
    days = max(1, min(int(body.get("days") or 30), 180))
    kind = str(body.get("kind") or "Any")
    trace.append({"step": "Worked out the place", "detail": place["label"]})
    jobs = [("claude", ai.search_events), ("ticketmaster", sources.ticketmaster), ("confstech", sources.confstech)]
    events, warnings = [], []
    with cf.ThreadPoolExecutor(3) as pool:
        futs = {pool.submit(fn, topic, place, days, kind): name for name, fn in jobs}
        for f in cf.as_completed(futs):
            try:
                ev, tr, w = f.result()
            except Exception as e:   # one broken source never stops the others
                ev, tr, w = [], [{"step": futs[f], "detail": f"Error: {type(e).__name__}"}], []
            events += ev; trace += tr; warnings += w
    seen, merged = set(), []
    for e in events:
        k = (e["url"].split("?")[0].rstrip("/").lower(), (e.get("start") or e.get("dateStart") or "")[:10])
        if k in seen or not safety.check(e["title"] + " " + (e.get("theme") or ""))["allowed"]:
            continue
        if kind != "Any" and kind.lower() not in (e.get("kind") or "").lower() and kind.lower() not in e["title"].lower():
            if e["source"] != "claude":
                continue
        if body.get("freeOnly") and e["cost"].get("free") is not True:
            continue
        seen.add(k); merged.append(e)
    merged.sort(key=lambda e: (e.get("start") or (e.get("dateStart") or "9999") + "T12"))
    trace.append({"step": "Merged, removed duplicates and sorted", "detail": f"{len(merged)} events" + (", free only" if body.get("freeOnly") else "")})
    if not merged and not any(status()["sources"][s] for s in ("claude", "ticketmaster")):
        warnings.append("Only confs.tech (tech conferences) is switched on. Add a Claude or Ticketmaster key for other topics.")
    return {"events": merged[:60], "place": place, "trace": trace, "warnings": warnings, "mode": "live"}


class Handler(BaseHTTPRequestHandler):
    server_version = "AmiEvents/" + VERSION

    def log_message(self, fmt, *args):
        if os.environ.get("AMI_QUIET") != "1":
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    # ---------- helpers ----------
    def _cors(self):
        origin = self.headers.get("Origin")
        if origin and origin in config.ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store" if ctype.startswith("application/json") else "no-cache")
        self._cors()
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("Request too large")
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            raise ValueError("Bad JSON")

    def _token(self):
        h = self.headers.get("Authorization") or ""
        return h[7:].strip() if h.startswith("Bearer ") else ""

    def _user(self):
        return store.user_for(self._token())

    def _ip(self):
        return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()

    # ---------- routes ----------
    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.send_header("Content-Length", "0"); self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/status":
            return self._send(200, status())
        if path == "/api/me":
            u = self._user()
            return self._send(200, {"user": {"name": u["name"], "email": u["email"]}}) if u else self._send(401, {"error": "Please log in."})
        if path == "/api/settings":
            if not config.DESKTOP:
                return self._send(404, {"error": "Not found"})
            return self._send(200, {"claude": config.masked(config.key("claude")), "ticketmaster": config.masked(config.key("ticketmaster"))})
        if path == "/js/config.js":
            platform = "desktop" if config.DESKTOP else "web"
            return self._send(200, f'window.AMI_CONFIG = {{ platform: "{platform}", serverUrl: "" }};\n'.encode(), "text/javascript; charset=utf-8")
        return self._static(path)

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        target = (config.WEB / path.lstrip("/")).resolve()
        if not str(target).startswith(str(config.WEB.resolve())) or not target.is_file():
            return self._send(404, {"error": "Not found"})
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if target.suffix == ".webmanifest":
            ctype = "application/manifest+json"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            body = self._body()
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        ip = self._ip()
        try:
            if path in ("/api/signup", "/api/login"):
                if limited(ip, "auth", 10):
                    return self._send(429, {"error": "Too many tries. Wait a minute and try again."})
                email = str(body.get("email") or "").strip().lower()
                pw = str(body.get("password") or "")
                if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 120:
                    return self._send(400, {"error": "Please enter a valid email address."})
                if len(pw) < 8 or len(pw) > 200:
                    return self._send(400, {"error": "Password must be at least 8 characters."})
                if path == "/api/signup":
                    name = str(body.get("name") or "").strip()[:60]
                    if not name:
                        return self._send(400, {"error": "Please enter your name."})
                    if not body.get("agree"):
                        return self._send(400, {"error": "Please confirm you are 13 or older and agree to the privacy policy."})
                    uid = store.create_user(name, email, pw)
                    if not uid:
                        return self._send(409, {"error": "An account with this email already exists. Log in instead."})
                    return self._send(200, {"token": store.new_session(uid), "user": {"name": name, "email": email}})
                row = store.verify(email, pw)
                if not row:
                    time.sleep(0.5)
                    return self._send(401, {"error": "Email or password is not right."})
                return self._send(200, {"token": store.new_session(row["id"]), "user": {"name": row["name"], "email": row["email"]}})

            if path == "/api/settings" and config.DESKTOP:
                if ip not in ("127.0.0.1", "::1"):
                    return self._send(403, {"error": "Settings can only be changed on this computer."})
                config.save_keys({"claude": str(body.get("claude") or ""), "ticketmaster": str(body.get("ticketmaster") or "")})
                return self._send(200, {"ok": True})
            if path == "/api/open" and config.DESKTOP:
                url = str(body.get("url") or "")
                if not url.startswith("https://") or ip not in ("127.0.0.1", "::1"):
                    return self._send(400, {"error": "Only https links can be opened."})
                webbrowser.open(url)
                return self._send(200, {"ok": True})

            user = self._user()
            if not user:
                return self._send(401, {"error": "Please log in again."})
            if path == "/api/logout":
                store.end_session(self._token()); return self._send(200, {"ok": True})
            if path == "/api/account/delete":
                if not store.verify(user["email"], str(body.get("password") or "")):
                    return self._send(401, {"error": "Password is not right."})
                store.delete_user(user["id"]); return self._send(200, {"ok": True})
            if path == "/api/search":
                if limited(ip, "search", 20):
                    return self._send(429, {"error": "Too many searches. Wait a minute."})
                return self._send(200, live_search(body))
            if path == "/api/chat":
                msg = str(body.get("message") or "").strip()[:400]
                v = safety.check(msg)
                if not v["allowed"]:
                    return self._send(200, {"reply": v["message"], "sources": []})
                if not config.key("claude"):
                    return self._send(200, {"mode": "sample", "reply": "Chat with Claude needs an API key on the server."})
                if limited(ip, "chat", 12):
                    return self._send(429, {"error": "Too many questions. Wait a minute."})
                return self._send(200, ai.chat(msg, body.get("context") or {}))
            if path == "/api/report":
                store.add_report(user["id"], str(body.get("kind") or "chat"), str(body.get("reason") or ""),
                                 str(body.get("note") or ""), str(body.get("content") or ""))
                return self._send(200, {"ok": True})
            return self._send(404, {"error": "Not found"})
        except Exception as e:     # never leak details to the client
            sys.stderr.write(f"error on {path}: {e!r}\n")
            return self._send(500, {"error": "Something went wrong on the server. Please try again."})


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]; s.close(); return ip
    except OSError:
        return "127.0.0.1"


def serve(host="127.0.0.1", port=8050):
    httpd = ThreadingHTTPServer((host, port), Handler)
    return httpd


def main():
    ap = argparse.ArgumentParser(description="Ami Events Finder server")
    ap.add_argument("--lan", action="store_true", help="listen on all network interfaces (phones on the same Wi-Fi)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8050)))
    a = ap.parse_args()
    host = os.environ.get("HOST") or ("0.0.0.0" if a.lan or os.environ.get("PORT") else "127.0.0.1")
    httpd = serve(host, a.port)
    s = status()["sources"]
    print(f"Ami Events Finder {VERSION} on http://localhost:{a.port}" + (f"  ·  phones: http://{lan_ip()}:{a.port}" if host == "0.0.0.0" else ""))
    print("Live sources: " + ", ".join(k for k, v in s.items() if v and k != "sample") + "  (sample events always available)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
