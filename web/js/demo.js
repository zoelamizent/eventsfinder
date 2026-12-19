/* Offline sample mode: searches the fictional sample events and answers simple chat questions.
   Runs entirely on the device, so the app works in class with no server and no internet. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./tz.js"), require("./safety.js"));
  else root.AmiDemo = factory(root.AmiTZ, root.AmiSafety);
})(typeof self !== "undefined" ? self : this, function (TZ, Safety) {
  const SYN = { "devfest": ["devfest", "dev fest", "gdg"], "ai": ["ai", "artificial intelligence", "llm", "machine learning", "genai"],
    "web development": ["web", "javascript", "frontend", "html", "css", "react"], "cybersecurity": ["security", "cyber", "infosec"],
    "legal": ["law", "legal", "lawyer", "attorney", "cle"], "coding": ["coding", "programming", "code", "developer", "software"],
    "data science": ["data", "analytics", "dashboards"], "healthcare": ["health", "medical", "medtech"], "design": ["ux", "ui", "design"],
    "startups": ["startup", "founder", "entrepreneur", "pitch"], "career": ["career", "jobs", "mentoring"], "cloud": ["cloud", "aws", "azure", "kubernetes", "devops"] };

  function words(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9+ ]/g, " ").split(/\s+/).filter(Boolean); }
  function topicMatches(ev, topic) {
    const q = String(topic || "").toLowerCase().trim();
    if (!q || q === "any" || q === "all") return true;
    const hay = (ev.title + " " + ev.theme + " " + ev.topics.join(" ") + " " + ev.kind + " " + ev.organizer).toLowerCase();
    if (hay.includes(q)) return true;
    for (const [k, list] of Object.entries(SYN)) {
      if (list.some((w) => q.includes(w)) || q.includes(k)) {
        if (hay.includes(k) || list.some((w) => (" " + hay + " ").includes(" " + w + " "))) return true;
      }
    }
    const qs = words(q).filter((w) => w.length > 2 && !["and", "the", "for", "events", "event", "meetup", "meetups"].includes(w));
    return qs.length > 0 && qs.every((w) => hay.includes(w));
  }
  function kindMatches(ev, kind) {
    if (!kind || kind === "Any") return true;
    return ev.kind.toLowerCase() === kind.toLowerCase();
  }
  /* Turn a stored sample (day offset + local time) into a dated event. */
  function materialize(s, now) {
    const [y, m, d] = TZ.dateInZone(now, s.timezone, s.dayOffset);
    const [hh, mm] = s.startLocal.split(":").map(Number);
    const start = TZ.zonedToUtc(y, m, d, hh, mm, s.timezone);
    const end = new Date(start.getTime() + s.minutes * 60000);
    const cost = s.cost.free ? { free: true, label: "Free" } : { free: false, label: `$${s.cost.amount} ${s.cost.currency}` };
    return Object.assign({}, s, { start: start.toISOString(), end: end.toISOString(), cost,
      url: "#register/" + s.id, sample: true });
  }
  function resolvePlace(place, places) {
    if (!place || place.type === "online") return { type: "online", label: "Online events" };
    if (place.type === "zip") {
      const z = String(place.zip || "").trim();
      if (!/^\d{5}$/.test(z)) return { error: "Please enter a 5-digit US ZIP code." };
      const hit = places.zips[z];
      if (!hit) return { type: "zip", zip: z, unknown: true, label: "ZIP " + z,
        note: "Sample mode only knows a few ZIP codes (for example 10001, 94103, 78701, 60601, 98101). Showing online events instead." };
      return { type: "zip", zip: z, city: hit[0], state: hit[1], label: `${hit[0]}, ${hit[1]} (ZIP ${z})` };
    }
    const city = String(place.city || "").trim(), st = String(place.state || "").trim().toUpperCase();
    if (!city || !st) return { error: "Please enter a city and choose a state." };
    return { type: "city", city, state: st, label: `${city}, ${st}` };
  }
  function search(params, data, places, rules, now) {
    now = now || new Date();
    const trace = [];
    const safe = Safety.check(params.topic, rules);
    trace.push({ step: "Checked the topic is allowed", detail: safe.allowed ? `"${params.topic || "any topic"}" is OK` : `Blocked: matched "${safe.term}"` });
    if (!safe.allowed) return { blocked: true, message: safe.message, events: [], trace };
    const place = resolvePlace(params.place, places);
    if (place.error) return { error: place.error, events: [], trace };
    trace.push({ step: "Worked out the place", detail: place.label + (place.note ? " · " + place.note : "") });
    const days = Number(params.days || 30);
    const until = now.getTime() + days * 86400000;
    let list = data.events.map((s) => materialize(s, now));
    trace.push({ step: "Loaded sample events", detail: `${list.length} fictional practice events (built into the app; no internet used)` });
    list = list.filter((e) => {
      if (place.type === "online" || place.unknown) return e.online;
      const sameCity = e.city.toLowerCase() === String(place.city).toLowerCase() && e.state === place.state;
      return sameCity || (params.includeOnline && e.online);
    });
    trace.push({ step: "Kept events in that place", detail: `${list.length} left` + (params.includeOnline ? " (online events included)" : "") });
    list = list.filter((e) => topicMatches(e, params.topic) && kindMatches(e, params.kind));
    trace.push({ step: "Matched topic and event type", detail: `${list.length} left` });
    list = list.filter((e) => new Date(e.start).getTime() >= now.getTime() && new Date(e.start).getTime() <= until);
    if (params.freeOnly) list = list.filter((e) => e.cost.free);
    list.sort((a, b) => a.start.localeCompare(b.start));
    trace.push({ step: "Kept the date window and sorted by date", detail: `next ${days} days${params.freeOnly ? ", free only" : ""}: ${list.length} events` });
    trace.push({ step: "Converted times", detail: "Each event shows its own time zone, plus your local time when different" });
    return { events: list, place, trace, mode: "sample" };
  }
  /* Rule-based answers about the events on screen. Clearly labelled as not AI. */
  function chat(question, ctx, rules) {
    const q = String(question || "").toLowerCase();
    const evs = (ctx && ctx.events) || [];
    const safe = Safety.check(question, rules);
    if (!safe.allowed) return { reply: safe.message };
    const list = (arr) => arr.slice(0, 5).map((e) => `• ${e.title} – ${new Date(e.start).toLocaleDateString("en-US", { month: "short", day: "numeric" })} (${e.cost.label})`).join("\n");
    if (/^(hi|hello|hey)\b/.test(q)) return { reply: "Hi! Ask me about the events on screen, for example: “Which ones are free?”, “What's on this weekend?” or “What is a DevFest?”" };
    if (/devfest|dev fest/.test(q) && /what|explain|mean/.test(q)) return { reply: "A DevFest is a one-day developer festival run by a local developer community: talks, hands-on codelabs and demos on topics like AI, Android, Cloud and Web. Many are free or low cost." };
    if (/meetup/.test(q) && /what|explain|mean/.test(q)) return { reply: "A meetup is a small, regular get-together of people who share an interest. Usually an evening talk or practice session, often free." };
    if (/\bcle\b|continuing legal/.test(q)) return { reply: "CLE means Continuing Legal Education: courses lawyers take to keep their licence. Check each seminar's page for credit details." };
    if (/time ?zone|my time|what time/.test(q)) return { reply: "Each card shows the event's own time and time zone. If you're in a different zone, the line “Your time” converts it for you." };
    if (!evs.length) return { reply: "Run a search first, then I can answer questions about the events in your list." };
    if (/free/.test(q)) { const f = evs.filter((e) => e.cost.free); return { reply: f.length ? `${f.length} free event(s):\n${list(f)}` : "None of the listed events are free. Tick “Free only” and search again, or widen the dates." }; }
    if (/cheap|lowest|price|cost/.test(q)) { const s = [...evs].sort((a, b) => (a.cost.free ? 0 : (a.cost.amount || 999)) - (b.cost.free ? 0 : (b.cost.amount || 999))); return { reply: "From lowest cost:\n" + list(s) }; }
    if (/online|virtual|remote/.test(q)) { const o = evs.filter((e) => e.online); return { reply: o.length ? "Online events:\n" + list(o) : "No online events in this list. Choose “Online” or tick “Include online events”." }; }
    if (/weekend/.test(q)) { const w = evs.filter((e) => [0, 6].includes(new Date(e.start).getDay())); return { reply: w.length ? "On weekends:\n" + list(w) : "None of these fall on a weekend." }; }
    if (/soon|next|first|earliest/.test(q)) return { reply: "Coming up first:\n" + list(evs) };
    if (/how many|count/.test(q)) return { reply: `There are ${evs.length} event(s) in your list.` };
    const hit = evs.find((e) => words(q).filter((w) => w.length > 3).some((w) => e.title.toLowerCase().includes(w)));
    if (hit) return { reply: `${hit.title} is run by ${hit.organizer}. Theme: ${hit.theme}. Cost: ${hit.cost.label}. ${hit.online ? "Online." : "At " + hit.venue + ", " + hit.city + ", " + hit.state + "."}` };
    return { reply: "In sample mode I answer simple questions about the listed events (free, cheapest, online, weekend, soonest) and explain event types. Connect a server with a Claude API key for open questions." };
  }
  return { search, chat, materialize, resolvePlace, topicMatches };
});
