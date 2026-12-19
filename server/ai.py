"""Claude features: topic check, web-search event finder, and chat. Used only when a Claude API key is set."""
import datetime as dt, json, re, urllib.parse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from .config import MODEL, FAST_MODEL, key
from . import safety

RULES_TEXT = ("This app is used by students. Only everyday, legal, all-ages topics are allowed. "
              "Never list, describe or help find adult, sexual, nightlife-for-adults or illegal events; if asked, refuse in one sentence.")


def client():
    import anthropic
    return anthropic.Anthropic(api_key=key("claude"), max_retries=2, timeout=90)


def as_dict(x):
    if hasattr(x, "model_dump"):
        return x.model_dump()
    return x


def classify_topic(topic):
    """Second opinion on the topic after the word list passed. Fails open (the word list already ran)."""
    if not topic or not key("claude"):
        return {"allowed": True}
    try:
        r = client().messages.create(
            model=FAST_MODEL, max_tokens=200,
            system="You decide whether an event-search topic is allowed in a student app. " + RULES_TEXT,
            messages=[{"role": "user", "content": f"Topic: {topic[:120]}"}],
            output_config={"format": {"type": "json_schema", "schema": {
                "type": "object", "additionalProperties": False,
                "properties": {"allowed": {"type": "boolean"}, "reason": {"type": "string"}},
                "required": ["allowed", "reason"]}}})
        text = "".join(b.get("text", "") for b in as_dict(r)["content"] if b.get("type") == "text")
        return json.loads(text)
    except Exception:
        return {"allowed": True}


def _run_with_tools(**kw):
    """Calls Claude and continues if the server-side web search pauses a long turn."""
    c = client()
    messages = list(kw.pop("messages"))
    content = []
    for _ in range(3):
        r = as_dict(c.messages.create(messages=messages, **kw))
        content += r["content"]
        if r.get("stop_reason") != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": r["content"]}]
    return content


def _domain(url):
    host = urllib.parse.urlparse(url).hostname or ""
    parts = host.lower().split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def _search_results(content):
    found = []
    for b in content:
        if b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list):
            for item in b["content"]:
                if item.get("url"):
                    found.append({"url": item["url"], "title": item.get("title", "")})
    return found


EVENT_FIELDS = {"title": {"type": "string"}, "organizer": {"type": ["string", "null"]}, "theme": {"type": ["string", "null"]},
                "kind": {"type": ["string", "null"]}, "start_local": {"type": ["string", "null"]}, "end_local": {"type": ["string", "null"]},
                "date": {"type": ["string", "null"]}, "timezone": {"type": ["string", "null"]}, "venue": {"type": ["string", "null"]},
                "city": {"type": ["string", "null"]}, "state": {"type": ["string", "null"]}, "online": {"type": ["boolean", "null"]},
                "is_free": {"type": ["boolean", "null"]}, "cost_label": {"type": ["string", "null"]}, "url": {"type": "string"}}
EVENTS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["events"],
                 "properties": {"events": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                                       "properties": EVENT_FIELDS, "required": list(EVENT_FIELDS)}}}}


def _to_utc(local, tz):
    try:
        d = dt.datetime.fromisoformat(local[:16]).replace(tzinfo=ZoneInfo(tz))
        return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, TypeError, ZoneInfoNotFoundError, KeyError):
        return None


def search_events(topic, place, days, kind="Any"):
    """Claude searches the web, then we keep only events whose link came from the search results."""
    if not key("claude"):
        return [], [], []
    today = dt.date.today()
    until = today + dt.timedelta(days=days)
    where = "online (virtual) events" if place["type"] == "online" else \
        f"in or near {place.get('city') or ''} {place.get('state') or ''} {('ZIP ' + place['zip']) if place.get('zip') else ''}".strip()
    tool = {"type": "web_search_20250305", "name": "web_search", "max_uses": 4}
    if place.get("state"):
        tool["user_location"] = {"type": "approximate", "country": "US", "region": place["state"], **({"city": place["city"]} if place.get("city") else {})}
    prompt = (f"Find up to 10 real, upcoming public events about: {topic or 'technology, careers and community'}.\n"
              f"Where: {where}. Dates: {today.isoformat()} to {until.isoformat()}. Event type: {kind or 'Any'} "
              "(conferences, DevFests, meetups, coding groups, workshops, seminars).\n"
              "Only include events you found in the search results, each with its official event or registration page URL. "
              "Return them inside <events></events> as a JSON array of objects with keys: title, organizer, theme (one line), kind, "
              "start_local (YYYY-MM-DDTHH:MM, event's local time) or null, end_local or null, date (YYYY-MM-DD) or null, "
              "timezone (IANA name like America/Chicago) or null, venue, city, state (2 letters), online (true/false), "
              "is_free (true/false/null if unknown), cost_label (e.g. \"$25\" or \"Free\" or null), url. Use null when unsure; never guess prices.")
    trace = [{"step": "Asked Claude to search the web", "detail": f"Model {MODEL}, up to 4 searches, {where}"}]
    try:
        content = _run_with_tools(model=MODEL, max_tokens=6000, system="You find real upcoming events for a student-friendly app. " + RULES_TEXT,
                                  tools=[tool], messages=[{"role": "user", "content": prompt}])
    except Exception as e:
        return [], trace + [{"step": "Claude web search", "detail": f"Failed ({type(e).__name__})"}], ["Claude web search didn't answer."]
    results = _search_results(content)
    queries = [b.get("input", {}).get("query") for b in content if b.get("type") == "server_tool_use"]
    trace.append({"step": "Claude searched", "detail": "; ".join(q for q in queries if q) or "no searches"})
    text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
    m = re.search(r"<events>\s*(\[.*?\])\s*</events>", text, re.S)
    raw = None
    if m:
        try:
            raw = json.loads(m.group(1))
        except ValueError:
            raw = None
    if raw is None and text.strip():
        try:   # second, tool-free call turns the answer into strict JSON
            r = as_dict(client().messages.create(model=FAST_MODEL, max_tokens=4000,
                messages=[{"role": "user", "content": "Convert the events in this text to JSON. Do not add events.\n\n" + text[:12000]}],
                output_config={"format": {"type": "json_schema", "schema": EVENTS_SCHEMA}}))
            raw = json.loads("".join(b.get("text", "") for b in r["content"] if b.get("type") == "text"))["events"]
            trace.append({"step": "Structured the answer", "detail": "Second call with a JSON schema"})
        except Exception:
            raw = []
    allowed_domains = {_domain(r["url"]) for r in results}
    out, dropped = [], 0
    for i, e in enumerate(raw or []):
        url = str(e.get("url") or "")
        if not url.startswith("https://") or _domain(url) not in allowed_domains:
            dropped += 1
            continue
        if not safety.check(f"{e.get('title', '')} {e.get('theme', '')}")["allowed"]:
            dropped += 1
            continue
        tz = e.get("timezone") or ""
        start = _to_utc(e["start_local"], tz) if e.get("start_local") and tz else None
        end = _to_utc(e["end_local"], tz) if e.get("end_local") and tz else None
        date = (e.get("date") or (e.get("start_local") or "")[:10]) or None
        if date:
            try:
                d = dt.date.fromisoformat(date[:10])
                if d < today or d > until:
                    continue
            except ValueError:
                date = None
        free = e.get("is_free")
        label = "Free" if free is True else (e.get("cost_label") or "Price on event page")
        out.append({"id": f"cl-{i}", "title": e.get("title", ""), "organizer": e.get("organizer") or "", "theme": e.get("theme") or "",
                    "kind": e.get("kind") or "Event", "start": start, "end": end, "timezone": tz if start else "",
                    "dateStart": None if start else date, "dateEnd": None, "online": bool(e.get("online")),
                    "venue": e.get("venue") or "", "city": e.get("city") or "", "state": e.get("state") or "",
                    "cost": {"free": True if free is True else (False if free is False else None), "label": label},
                    "url": url, "source": "claude"})
    trace.append({"step": "Checked Claude's list", "detail": f"Kept {len(out)} events; dropped {dropped} whose link wasn't in the search results or failed the topic check"})
    return out, trace, []


def chat(message, ctx):
    """Answers a question. Sends only the question and the events on screen (no account details)."""
    events = (ctx or {}).get("events", [])[:15]
    query = (ctx or {}).get("query") or {}
    system = ("You are Ami, the assistant inside Ami Events Finder, a student-friendly app that lists conferences, DevFests, meetups, "
              "coding groups and seminars. " + RULES_TEXT + " Keep answers under 150 words, plain language. Use the events list when it "
              "answers the question; otherwise you may search the web. Don't invent dates, prices or links: say what you don't know "
              "and point to the event page. Mention time zones when giving times.")
    body = (f"Events on the user's screen (JSON):\n{json.dumps(events)[:12000]}\n\n"
            f"Their search: {json.dumps(query)[:600]}\n\nToday is {dt.date.today().isoformat()}.\n\nQuestion: {message[:400]}")
    content = _run_with_tools(model=MODEL, max_tokens=1200, system=system,
                              tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}],
                              messages=[{"role": "user", "content": body}])
    reply = "".join(b.get("text", "") for b in content if b.get("type") == "text").strip()
    sources, seen = [], set()
    for b in content:
        for c in (b.get("citations") or []) if b.get("type") == "text" else []:
            if c.get("url") and c["url"] not in seen:
                seen.add(c["url"]); sources.append({"url": c["url"], "title": c.get("title") or c["url"]})
    queries = [b.get("input", {}).get("query") for b in content if b.get("type") == "server_tool_use"]
    trace = [{"step": "Chat question checked", "detail": "Allowed topic"},
             {"step": "Asked Claude", "detail": f"{MODEL}; sent your question and {len(events)} on-screen events (no account details)"},
             {"step": "Web searches", "detail": "; ".join(q for q in queries if q) or "none needed"}]
    return {"reply": reply or "Sorry, I couldn't answer that.", "sources": [s for s in sources if s["url"].startswith("https://")][:5], "trace": trace}
