"""Live event sources. Each returns (events, trace_steps, warnings) in one shared event format:
{id, title, organizer, theme, kind, start, end, timezone, dateStart, dateEnd, online, venue, city, state,
 cost:{free, label}, url, source}. 'start'/'end' are UTC ISO strings; date-only events use dateStart/dateEnd."""
import datetime as dt, json, re, urllib.parse, urllib.request
from .config import DATA, OPEN_DATA, key

UA = {"User-Agent": "AmiEventsFinder/1.0 (+https://amizentai.com)"}
PLACES = json.loads((DATA / "places.json").read_text())


def get_json(url, timeout=12):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def utcnow():
    return dt.datetime.now(dt.timezone.utc)


def resolve_place(place, trace):
    """Adds city/state to a ZIP using the local table or the free Zippopotam.us lookup."""
    p = dict(place or {"type": "online"})
    if p.get("type") == "zip":
        z = str(p.get("zip", "")).strip()
        if not re.fullmatch(r"\d{5}", z):
            return {"error": "Please enter a 5-digit US ZIP code."}
        p["zip"] = z
        if z in PLACES["zips"]:
            p["city"], p["state"] = PLACES["zips"][z]
        else:
            try:
                j = get_json(f"https://api.zippopotam.us/us/{z}", timeout=6)
                pl = j["places"][0]
                p["city"], p["state"] = pl["place name"], pl["state abbreviation"]
                trace.append({"step": "Looked up the ZIP code", "detail": f"Zippopotam.us: {z} → {p['city']}, {p['state']}"})
            except Exception:
                trace.append({"step": "Looked up the ZIP code", "detail": f"Couldn't find a city for {z}; searching by ZIP only"})
        p["label"] = f"{p['city']}, {p['state']} (ZIP {z})" if p.get("city") else f"ZIP {z}"
    elif p.get("type") == "city":
        p["city"], p["state"] = str(p.get("city", "")).strip(), str(p.get("state", "")).strip().upper()
        if not p["city"] or p["state"] not in PLACES["states"]:
            return {"error": "Please enter a city and choose a state."}
        p["label"] = f"{p['city']}, {p['state']}"
    else:
        p = {"type": "online", "label": "Online events"}
    return p


# ---------------- Ticketmaster Discovery API ----------------
def ticketmaster(topic, place, days, kind=None):
    k = key("ticketmaster")
    if not k:
        return [], [], []
    if place["type"] == "online":
        return [], [{"step": "Ticketmaster", "detail": "Skipped: it lists in-person events only"}], []
    now = utcnow().replace(microsecond=0)
    q = {"apikey": k, "countryCode": "US", "size": "30", "sort": "date,asc",
         "startDateTime": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
         "endDateTime": (now + dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if topic:
        q["keyword"] = topic
    if place["type"] == "zip" and not place.get("city"):
        q["postalCode"] = place["zip"]
    else:
        q["city"], q["stateCode"] = place["city"], place["state"]
    url = "https://app.ticketmaster.com/discovery/v2/events.json?" + urllib.parse.urlencode(q)
    shown = url.replace(k, "•••")
    try:
        data = get_json(url)
    except Exception as e:
        return [], [{"step": "Ticketmaster", "detail": f"Request failed ({type(e).__name__})"}], ["Ticketmaster didn't answer."]
    out = []
    for e in (data.get("_embedded") or {}).get("events", []):
        start = (e.get("dates") or {}).get("start") or {}
        venue = ((e.get("_embedded") or {}).get("venues") or [{}])[0]
        cls = (e.get("classifications") or [{}])[0]
        pr = (e.get("priceRanges") or [None])[0]
        if pr and pr.get("min") == 0 and pr.get("max") == 0:
            cost = {"free": True, "label": "Free"}
        elif pr and pr.get("min") is not None:
            lo, hi = pr.get("min"), pr.get("max")
            cost = {"free": False, "label": f"${lo:,.0f}" + (f"–${hi:,.0f}" if hi and hi != lo else "") + f" {pr.get('currency', 'USD')}"}
        else:
            cost = {"free": None, "label": "Price on ticket page"}
        ev = {"id": "tm-" + str(e.get("id")), "title": e.get("name", ""), "url": e.get("url", ""),
              "organizer": (e.get("promoter") or {}).get("name") or venue.get("name") or "",
              "theme": " · ".join(x for x in [((cls.get("segment") or {}).get("name")), ((cls.get("genre") or {}).get("name"))] if x and x != "Undefined") or (e.get("info") or "")[:140],
              "kind": ((cls.get("segment") or {}).get("name")) or "Event", "timezone": (e.get("dates") or {}).get("timezone") or "",
              "start": start.get("dateTime"), "end": None, "dateStart": start.get("localDate"), "online": False,
              "venue": venue.get("name", ""), "city": (venue.get("city") or {}).get("name", ""),
              "state": (venue.get("state") or {}).get("stateCode", ""), "cost": cost, "source": "ticketmaster"}
        if not ev["start"]:
            ev["start"] = None
        if ev["url"].startswith("https://"):
            out.append(ev)
    return out, [{"step": "Ticketmaster Discovery API", "detail": f"GET {shown[:150]}… → {len(out)} events"}], []


# ---------------- confs.tech open data (GitHub) ----------------
CONF_TOPICS = {
    "javascript": ["javascript", "js", "web", "frontend", "front end", "react", "node", "vue", "angular"],
    "typescript": ["typescript"], "css": ["css"], "python": ["python", "django", "flask"],
    "data": ["data", "machine learning", "ml", "ai", "artificial intelligence", "analytics", "llm"],
    "devops": ["devops", "cloud", "kubernetes", "sre", "platform"], "security": ["security", "cyber", "infosec"],
    "ux": ["design", "ux", "ui"], "android": ["android", "kotlin"], "ios": ["ios", "swift"], "rust": ["rust"],
    "golang": ["golang", "go lang"], "php": ["php"], "ruby": ["ruby", "rails"], "dotnet": [".net", "dotnet", "c#"],
    "testing": ["testing", "qa"], "leadership": ["leadership", "management", "career"], "accessibility": ["accessibility", "a11y"],
    "general": ["devfest", "dev fest", "developer", "developers", "tech", "technology", "coding", "software", "programming", "hackathon"],
    "product": ["product"], "iot": ["iot", "hardware"], "graphql": ["graphql"], "performance": ["performance"],
}


def conf_files(topic):
    t = " " + (topic or "").lower() + " "
    files = [f for f, words in CONF_TOPICS.items() if any((" " + w + " ") in t or (len(w) > 3 and w in t) for w in words)]
    return files or (["general"] if not topic else [])


def confstech(topic, place, days, kind=None):
    if not OPEN_DATA:
        return [], [], []
    files = conf_files(topic)
    if not files:
        return [], [{"step": "confs.tech open data", "detail": "Skipped: it only covers software and tech topics"}], []
    today = utcnow().date()
    until = today + dt.timedelta(days=days)
    out, fetched = [], []
    for year in sorted({today.year, until.year}):
        for f in files[:4]:
            url = f"https://raw.githubusercontent.com/tech-conferences/conference-data/main/conferences/{year}/{f}.json"
            try:
                items = get_json(url, timeout=8)
                fetched.append(f"{year}/{f}.json")
            except Exception:
                continue
            for c in items:
                try:
                    s = dt.date.fromisoformat(c["startDate"])
                    e = dt.date.fromisoformat(c.get("endDate") or c["startDate"])
                except (KeyError, ValueError):
                    continue
                if e < today or s > until:
                    continue
                city = c.get("city") or ""
                online = bool(c.get("online"))
                usa = (c.get("country") or "").replace(".", "").upper() in ("USA", "US", "UNITED STATES")
                if place["type"] == "online":
                    if not online:
                        continue
                else:
                    want = (place.get("city") or "").lower()
                    here = usa and want and city.lower().split(",")[0].strip() == want
                    if not here and not (online and place.get("includeOnline")):
                        continue
                st = city.split(",")[1].strip() if "," in city else ""
                out.append({"id": "ct-" + re.sub(r"\W+", "-", c.get("name", ""))[:40] + "-" + c["startDate"],
                            "title": c.get("name", ""), "url": c.get("url", ""), "organizer": "",
                            "theme": f"{f.capitalize()} conference", "kind": "Conference", "timezone": "",
                            "start": None, "end": None, "dateStart": c["startDate"], "dateEnd": c.get("endDate") or c["startDate"],
                            "online": online, "venue": "Online" if online and not city else "", "city": city.split(",")[0],
                            "state": st, "cost": {"free": None, "label": "Price on event page"}, "source": "confstech"})
    out = [o for o in out if o["url"].startswith("https://")]
    return out, [{"step": "confs.tech open data (GitHub)", "detail": f"Read {', '.join(fetched) or 'no files'} → {len(out)} conferences"}], []
