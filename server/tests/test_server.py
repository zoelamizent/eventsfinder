"""Offline tests: no internet and no real API keys are used (network calls are replaced by fixtures)."""
import json, os, pathlib, sys, tempfile, threading, types, unittest, urllib.request, urllib.error, datetime as dt

TMP = tempfile.mkdtemp()
os.environ.update({"AMI_HOME": TMP, "AMI_DB": os.path.join(TMP, "test.db"), "AMI_QUIET": "1", "AMI_DESKTOP": "0"})
os.environ.pop("ANTHROPIC_API_KEY", None); os.environ.pop("TICKETMASTER_API_KEY", None)
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from server import app, sources, safety, ai, config  # noqa: E402

TODAY = dt.date.today()
D = lambda n: (TODAY + dt.timedelta(days=n)).isoformat()
CONF = [{"name": "DevFest Austin", "url": "https://devfest.example.org", "startDate": D(10), "endDate": D(10), "city": "Austin, TX", "country": "U.S.A.", "online": False},
        {"name": "Python Online Summit", "url": "https://pyonline.example.org", "startDate": D(20), "endDate": D(21), "online": True},
        {"name": "Old Conf", "url": "https://old.example.org", "startDate": D(-30), "endDate": D(-29), "city": "Austin, TX", "country": "U.S.A."},
        {"name": "Berlin JS", "url": "https://berlin.example.org", "startDate": D(12), "city": "Berlin", "country": "Germany"}]
TM = {"_embedded": {"events": [{"id": "abc", "name": "Austin Tech Expo", "url": "https://www.ticketmaster.com/event/abc",
       "dates": {"start": {"localDate": D(5), "dateTime": D(5) + "T23:00:00Z"}, "timezone": "America/Chicago"},
       "promoter": {"name": "Expo Group"}, "classifications": [{"segment": {"name": "Miscellaneous"}, "genre": {"name": "Fairs & Festivals"}}],
       "priceRanges": [{"min": 0, "max": 0, "currency": "USD"}],
       "_embedded": {"venues": [{"name": "Austin Convention Center", "city": {"name": "Austin"}, "state": {"stateCode": "TX"}}]}}]}}


def fake_get_json(url, timeout=12):
    if "raw.githubusercontent.com" in url:
        if f"/{TODAY.year}/general.json" in url or f"/{TODAY.year}/python.json" in url:
            return CONF
        raise urllib.error.HTTPError(url, 404, "nf", None, None)
    if "ticketmaster.com" in url:
        return TM
    if "zippopotam" in url:
        return {"places": [{"place name": "Austin", "state abbreviation": "TX"}]}
    raise AssertionError("unexpected URL " + url)


sources.get_json = fake_get_json


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = app.serve("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def call(self, method, path, body=None, token=None, headers=None):
        h = {"Content-Type": "application/json", **(headers or {})}
        if token:
            h["Authorization"] = "Bearer " + token
        req = urllib.request.Request(self.base + path, method=method, headers=h, data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read() or b"{}"), r.headers
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}"), e.headers

    def signup(self, email):
        s, j, _ = self.call("POST", "/api/signup", {"name": "Zoe", "email": email, "password": "correct-horse", "agree": True})
        self.assertEqual(s, 200, j)
        return j["token"]

    def test_status_static_config(self):
        s, j, _ = self.call("GET", "/api/status")
        self.assertEqual(s, 200); self.assertFalse(j["sources"]["claude"]); self.assertTrue(j["sources"]["confstech"])
        with urllib.request.urlopen(self.base + "/") as r:
            self.assertIn(b"Ami Events Finder", r.read())
        with urllib.request.urlopen(self.base + "/js/config.js") as r:
            self.assertIn(b'platform: "web"', r.read())
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(self.base + "/../server/app.py")

    def test_account_lifecycle(self):
        s, j, _ = self.call("POST", "/api/signup", {"name": "A", "email": "a@x.org", "password": "12345678"})
        self.assertEqual(s, 400)  # must agree
        tok = self.signup("life@x.org")
        self.assertEqual(self.call("POST", "/api/signup", {"name": "Z", "email": "life@x.org", "password": "abcdefgh", "agree": True})[0], 409)
        self.assertEqual(self.call("POST", "/api/login", {"email": "life@x.org", "password": "wrong-pass"})[0], 401)
        s, j, _ = self.call("POST", "/api/login", {"email": "LIFE@x.org", "password": "correct-horse"})
        self.assertEqual(s, 200)
        self.assertEqual(self.call("GET", "/api/me", token=j["token"])[1]["user"]["email"], "life@x.org")
        self.assertEqual(self.call("POST", "/api/report", {"kind": "chat", "reason": "Offensive", "content": "x"}, token=tok)[0], 200)
        self.assertEqual(self.call("POST", "/api/account/delete", {"password": "nope-nope"}, token=tok)[0], 401)
        self.assertEqual(self.call("POST", "/api/account/delete", {"password": "correct-horse"}, token=tok)[0], 200)
        self.assertEqual(self.call("GET", "/api/me", token=j["token"])[0], 401)

    def test_search_needs_login_and_blocks_adult_topics(self):
        self.assertEqual(self.call("POST", "/api/search", {"topic": "AI"})[0], 401)
        tok = self.signup("block@x.org")
        s, j, _ = self.call("POST", "/api/search", {"topic": "adults only party", "place": {"type": "online"}}, token=tok)
        self.assertTrue(j["blocked"]); self.assertEqual(j["events"], [])
        s, j, _ = self.call("POST", "/api/chat", {"message": "find porn events"}, token=tok)
        self.assertIn("aren't allowed", j["reply"])

    def test_live_search_confstech_and_ticketmaster(self):
        tok = self.signup("live@x.org")
        os.environ["TICKETMASTER_API_KEY"] = "tm-test-key"
        try:
            s, j, _ = self.call("POST", "/api/search", {"topic": "devfest", "place": {"type": "zip", "zip": "78701"}, "days": 30, "includeOnline": True}, token=tok)
        finally:
            os.environ.pop("TICKETMASTER_API_KEY")
        self.assertEqual(s, 200, j)
        titles = [e["title"] for e in j["events"]]
        self.assertIn("DevFest Austin", titles); self.assertIn("Austin Tech Expo", titles)
        self.assertNotIn("Old Conf", titles); self.assertNotIn("Berlin JS", titles)
        tm = next(e for e in j["events"] if e["source"] == "ticketmaster")
        self.assertEqual(tm["cost"], {"free": True, "label": "Free"}); self.assertEqual(tm["organizer"], "Expo Group")
        self.assertEqual(tm["timezone"], "America/Chicago")
        ct = next(e for e in j["events"] if e["title"] == "DevFest Austin")
        self.assertIsNone(ct["cost"]["free"])   # unknown price is never shown as Free
        self.assertTrue(any("Ticketmaster" in t["step"] for t in j["trace"]))
        self.assertTrue(all("tm-test-key" not in t["detail"] for t in j["trace"]))  # key is hidden in the explanation

    def test_cors_for_mobile_apps(self):
        s, j, h = self.call("GET", "/api/status", headers={"Origin": "capacitor://localhost"})
        self.assertEqual(h.get("Access-Control-Allow-Origin"), "capacitor://localhost")
        s, j, h = self.call("GET", "/api/status", headers={"Origin": "https://evil.example"})
        self.assertIsNone(h.get("Access-Control-Allow-Origin"))


class Safety(unittest.TestCase):
    def test_same_answers_as_the_app(self):
        cases = json.loads((ROOT / "tests-web" / "safety_cases.json").read_text())
        for t in cases["allowed"]:
            self.assertTrue(safety.check(t)["allowed"], t)
        for t in cases["blocked"]:
            self.assertFalse(safety.check(t)["allowed"], t)


class FakeClaude:
    """Stands in for anthropic.Anthropic so the Claude code paths run without a key or network."""
    def __init__(self, content):
        self.content = content
        self.messages = self
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        if "output_config" in kw:
            return {"content": [{"type": "text", "text": json.dumps({"allowed": True, "reason": "ok"})}], "stop_reason": "end_turn"}
        return {"content": self.content, "stop_reason": "end_turn"}


class ClaudeParts(unittest.TestCase):
    def setUp(self):
        os.environ["ANTHROPIC_API_KEY"] = "sk-test"

    def tearDown(self):
        os.environ.pop("ANTHROPIC_API_KEY")
        ai.client = self._orig

    def use(self, content):
        self._orig = ai.client
        fake = FakeClaude(content)
        ai.client = lambda: fake
        return fake

    def test_search_keeps_only_links_from_search_results(self):
        events = [{"title": "Seattle AI Meetup", "organizer": "Seattle AI Group", "theme": "LLM demos", "kind": "Meetup",
                   "start_local": D(8) + "T18:30", "end_local": D(8) + "T20:30", "date": None, "timezone": "America/Los_Angeles",
                   "venue": "Hub", "city": "Seattle", "state": "WA", "online": False, "is_free": True, "cost_label": "Free",
                   "url": "https://www.meetup.com/seattle-ai/events/1/"},
                  {"title": "Made Up Conf", "url": "https://not-in-results.example/conf", "date": D(9), "timezone": None,
                   "start_local": None, "is_free": None, "cost_label": None}]
        fake = self.use([{"type": "server_tool_use", "name": "web_search", "input": {"query": "Seattle AI meetup"}},
                         {"type": "web_search_tool_result", "content": [{"type": "web_search_result", "url": "https://www.meetup.com/seattle-ai/", "title": "Seattle AI"}]},
                         {"type": "text", "text": "Here you go <events>" + json.dumps(events) + "</events>"}])
        out, trace, _ = ai.search_events("AI", {"type": "city", "city": "Seattle", "state": "WA"}, 30)
        self.assertEqual([e["title"] for e in out], ["Seattle AI Meetup"])
        self.assertTrue(out[0]["start"].endswith("Z")); self.assertEqual(out[0]["cost"]["label"], "Free")
        tool = fake.calls[0]["tools"][0]
        self.assertEqual(tool["user_location"]["region"], "WA")
        self.assertTrue(any("dropped 1" in t["detail"] for t in trace))

    def test_chat_returns_reply_and_sources(self):
        self.use([{"type": "text", "text": "Two are free.", "citations": [{"type": "web_search_result_location", "url": "https://example.org/a", "title": "A"}]}])
        r = ai.chat("which are free?", {"events": [{"title": "X"}]})
        self.assertEqual(r["reply"], "Two are free."); self.assertEqual(r["sources"][0]["url"], "https://example.org/a")


if __name__ == "__main__":
    unittest.main()
