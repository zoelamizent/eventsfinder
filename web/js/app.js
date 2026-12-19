/* Screen logic shared by desktop, iPhone, Android and the browser. */
(function () {
  const $ = (s, el) => (el || document).querySelector(s), $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const Api = window.AmiApi;
  const viewerTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  const state = { user: null, events: [], lastQuery: null, authMode: "signup", reportText: "" };
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("show"), 1800); }
  function show(view) { $$(".view").forEach((v) => v.classList.add("hidden")); $(view).classList.remove("hidden"); $("#chatFab").classList.toggle("hidden", view !== "#viewSearch"); }

  function setBadge() {
    const b = $("#modeBadge"), live = Api.liveSources();
    if (live.includes("claude") || live.includes("ticketmaster")) { b.textContent = "LIVE"; b.className = "badge live"; b.title = "Live sources: " + live.map(labelSource).join(", "); }
    else { b.textContent = "SAMPLE"; b.className = "badge sample"; b.title = "Sample events only"; }
    const sel = $("#sourceSel");
    sel.innerHTML = '<option value="sample">Sample events (practice, offline)</option>';
    const strong = live.includes("claude") || live.includes("ticketmaster");
    if (live.length) { sel.insertAdjacentHTML("afterbegin", `<option value="live">Live: ${esc(live.map(labelSource).join(" + "))}</option>`); sel.value = strong ? "live" : "sample"; }
    $("#accountWhere").textContent = Api.mode === "server" ? "Your account is kept on the Ami server." : "No server connected: your account is saved on this device only.";
    $("#explainAccounts").textContent = Api.mode === "server" ? "stored on the server (passwords hashed with scrypt)." : "stored on this device (passwords hashed with PBKDF2).";
    $("#explainChat").textContent = Api.chatIsAI() ? "Claude answers through the server, using web search when needed." : "simple built-in rules in sample mode; Claude when a server has an API key.";
    $("#chatMode").textContent = Api.chatIsAI() ? "Claude · may search the web" : "Sample mode · built-in answers";
  }
  const labelSource = (s) => ({ claude: "Claude web search", ticketmaster: "Ticketmaster", confstech: "confs.tech", sample: "Sample" }[s] || s);

  /* ---------- auth ---------- */
  function setAuthMode(m) {
    state.authMode = m;
    $$(".tab").forEach((t) => t.classList.toggle("on", t.dataset.auth === m));
    $$(".only-signup").forEach((el) => el.classList.toggle("hidden", m !== "signup"));
    $("#authSubmit").textContent = m === "signup" ? "Create account" : "Log in";
    $("#authForm").password.autocomplete = m === "signup" ? "new-password" : "current-password";
    $("#authMsg").textContent = "";
  }
  async function onAuth(e) {
    e.preventDefault(); const f = e.target; $("#authMsg").textContent = "";
    try {
      state.user = state.authMode === "signup" ? await Api.signup(f.name.value, f.email.value, f.password.value, f.agree.checked) : await Api.login(f.email.value, f.password.value);
      f.password.value = ""; enterApp(); toast("Welcome, " + (state.user.name || "friend"));
    } catch (err) { $("#authMsg").textContent = err.message; }
  }
  function enterApp() { show("#viewSearch"); $("#setAccount").textContent = `Signed in as ${state.user.name} (${state.user.email})`; }

  /* ---------- search ---------- */
  function readForm() {
    const f = $("#searchForm"), where = f.where.value;
    return { place: where === "zip" ? { type: "zip", zip: f.zip.value.trim() } : where === "city" ? { type: "city", city: f.city.value.trim(), state: f.state.value } : { type: "online" },
      topic: f.topic.value.trim(), kind: f.kind.value, days: Number(f.days.value), freeOnly: f.freeOnly.checked, includeOnline: f.includeOnline.checked, source: f.source.value };
  }
  async function onSearch(e) {
    if (e) e.preventDefault();
    const q = readForm(); state.lastQuery = q; $("#searchMsg").textContent = "";
    const blocked = AmiSafety.check(q.topic, Api.data.rules);
    if (!blocked.allowed) { $("#searchMsg").textContent = blocked.message; renderTrace([{ step: "Checked the topic is allowed", detail: "Blocked before searching" }]); return; }
    $("#resultsList").innerHTML = `<p class="muted empty">${q.source === "live" ? "Searching live sources… this can take 10–30 seconds." : "Searching…"}</p>`;
    try {
      const r = await Api.search(q);
      if (r.blocked || r.error) { $("#searchMsg").textContent = r.message || r.error; $("#resultsList").innerHTML = ""; renderTrace(r.trace || []); return; }
      state.events = r.events || [];
      $("#resultsTitle").textContent = r.place ? "Events · " + r.place.label : "Events";
      $("#resultsCount").textContent = `${state.events.length} found`;
      renderResults(r); renderTrace(r.trace || []);
      if (r.place && r.place.note) toast(r.place.note);
    } catch (err) { $("#resultsList").innerHTML = ""; $("#searchMsg").textContent = err.message; if (err.status === 401) logoutLocal(); }
  }
  function renderResults(r) {
    const box = $("#resultsList");
    if (!state.events.length) { box.innerHTML = `<p class="muted empty">No events matched. Try a wider date range, another topic, or tick “Include online events”.${(r.warnings || []).map((w) => "<br>" + esc(w)).join("")}</p>`; return; }
    box.innerHTML = state.events.map((ev, i) => {
      const t = AmiTZ.describe(ev, viewerTz);
      const where = ev.online ? "Online" : [ev.venue, ev.city && (ev.city + (ev.state ? ", " + ev.state : ""))].filter(Boolean).join(" · ");
      const free = ev.cost && ev.cost.free === true;
      return `<article class="ev">
        <div class="ev-top"><h3>${esc(ev.title)}</h3><span class="price ${free ? "free" : ""}">${esc(free ? "Free" : (ev.cost && ev.cost.label) || "See event page")}</span></div>
        <div class="who">Hosted by <b>${esc(ev.organizer || "see event page")}</b></div>
        ${ev.theme ? `<div class="theme">${esc(ev.theme)}</div>` : ""}
        <div class="when">🗓 ${esc(t.main)}</div>${t.yours ? `<div class="yours">${esc(t.yours)}</div>` : ""}
        <div class="where">📍 ${esc(where || "Location on event page")}</div>
        <div class="tags">${ev.kind ? `<span class="tag">${esc(ev.kind)}</span>` : ""}<span class="tag src">${esc(ev.sample ? "Sample (practice)" : labelSource(ev.source))}</span></div>
        <div class="ev-actions"><button class="primary" data-reg="${i}">Register ↗</button><button data-ask="${i}">Ask about it</button></div>
      </article>`;
    }).join("");
  }
  function renderTrace(trace) {
    $("#traceList").innerHTML = trace.map((t) => `<li><b>${esc(t.step)}</b><span>${esc(t.detail || "")}</span></li>`).join("") || '<li class="muted">No steps yet.</li>';
  }
  function openRegister(ev) {
    if (ev.sample) {
      $("#regTitle").textContent = ev.title;
      const t = AmiTZ.describe(ev, viewerTz);
      $("#regMeta").textContent = `${ev.organizer} · ${t.main} · ${ev.cost.label}`;
      $("#regName").value = state.user ? state.user.name : ""; $("#regEmail").value = state.user ? state.user.email : ""; $("#regDone").textContent = "";
      $("#dlgRegister").showModal(); return;
    }
    Api.openExternal(ev.url);
  }

  /* ---------- chat ---------- */
  function addBubble(text, who, extra) {
    const b = document.createElement("div"); b.className = "bubble " + who; b.textContent = text;
    if (extra && extra.sources && extra.sources.length) {
      for (const s of extra.sources.slice(0, 4)) { const a = document.createElement("a"); a.className = "src"; a.href = "#"; a.textContent = "↗ " + (s.title || s.url); a.onclick = (e) => { e.preventDefault(); Api.openExternal(s.url); }; b.appendChild(a); }
    }
    if (who === "ai" && extra && extra.reportable) { const r = document.createElement("button"); r.className = "rep"; r.type = "button"; r.textContent = "Report this answer"; r.onclick = () => { state.reportText = text; $("#dlgReport").showModal(); }; b.appendChild(r); }
    $("#chatLog").appendChild(b); $("#chatLog").scrollTop = 1e9; return b;
  }
  function needConsent() {
    return new Promise((res) => {
      if (!Api.chatIsAI() || Api.LS.get("ami.chatConsent", false)) return res(true);
      $("#consentText").textContent = "To answer, Ami sends your question and the events on your screen to Anthropic's Claude AI service through the Ami server, and Claude may search the web. Your password and account details are not sent. Allow this?";
      const d = $("#dlgConsent"); d.returnValue = ""; d.showModal();
      d.addEventListener("close", function h() { d.removeEventListener("close", h); const ok = d.returnValue === "yes"; if (ok) Api.LS.set("ami.chatConsent", true); res(ok); });
    });
  }
  async function ask(q) {
    if (!q) return;
    addBubble(q, "me");
    const safe = AmiSafety.check(q, Api.data.rules);
    if (!safe.allowed) { addBubble(safe.message, "ai"); return; }
    if (!(await needConsent())) { addBubble("No problem. Chat stays off until you allow it (Settings has the privacy policy).", "ai"); return; }
    const wait = addBubble("…", "ai");
    try {
      const ctx = { query: state.lastQuery, events: state.events.slice(0, 15).map((e) => ({ title: e.title, organizer: e.organizer, theme: e.theme, start: e.start, end: e.end, dateStart: e.dateStart, timezone: e.timezone, online: e.online, city: e.city, state: e.state, venue: e.venue, cost: e.cost, kind: e.kind, url: e.sample ? "" : e.url })) };
      const r = await Api.chat(q, ctx); wait.remove();
      addBubble(r.reply, "ai", { sources: r.sources, reportable: true });
      if (r.trace) renderTrace(r.trace);
    } catch (err) { wait.remove(); addBubble(err.message, "ai"); }
  }

  /* ---------- settings ---------- */
  function logoutLocal() { state.user = null; show("#viewWelcome"); setAuthMode("login"); }
  async function openSettings() {
    const d = $("#dlgSettings"); $("#setMsg").textContent = "";
    $("#setVersion").textContent = `Version ${Api.status ? Api.status.version : "1.0.0"} · ${Api.cfg.platform} · ${Api.mode === "server" ? "server " + (Api.base || "(this computer)") : "device mode"}`;
    $("#setServerBox").classList.toggle("hidden", Api.cfg.platform === "desktop");
    $("#setServer").value = Api.LS.get("ami.serverUrl", null) || Api.cfg.serverUrl || "";
    const desk = Api.cfg.platform === "desktop" && Api.mode === "server";
    $("#setKeysBox").classList.toggle("hidden", !desk);
    if (desk) { try { const s = await Api.settings(); $("#setClaude").placeholder = s.claude ? "Saved: " + s.claude : "sk-ant-…"; $("#setTm").placeholder = s.ticketmaster ? "Saved: " + s.ticketmaster : "optional"; } catch (e) {} }
    $("#btnLogout").classList.toggle("hidden", !state.user); $("#btnDelete").classList.toggle("hidden", !state.user);
    d.showModal();
  }

  async function boot() {
    await Api.init();
    $("#stateSel").innerHTML = '<option value="">State…</option>' + Object.entries(Api.data.places.states).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
    $("#topicChips").innerHTML = ["AI", "DevFest", "Python", "Web development", "Cybersecurity", "Legal", "Data science", "Startups", "Healthcare", "Design"].map((t) => `<button type="button" class="chip">${t}</button>`).join("");
    setBadge(); setAuthMode("signup");
    if (Api.serverError && Api.cfg.platform !== "desktop") toast("Server not reachable, using sample events on this device.");
    $("#chatLog").innerHTML = ""; addBubble(Api.chatIsAI() ? "Hi! Ask me anything about these events, or about events in general. I can search the web." : "Hi! In sample mode I answer simple questions about the events on screen. Try “Which ones are free?”", "ai");
    state.user = await Api.me();
    if (state.user) enterApp(); else show("#viewWelcome");
  }

  document.addEventListener("DOMContentLoaded", () => {
    $$(".tab").forEach((t) => t.addEventListener("click", () => setAuthMode(t.dataset.auth)));
    $("#authForm").addEventListener("submit", onAuth);
    $("#searchForm").addEventListener("submit", onSearch);
    $$('input[name="where"]').forEach((r) => r.addEventListener("change", () => {
      const v = $("#searchForm").where.value; $(".where-zip").classList.toggle("hidden", v !== "zip"); $(".where-city").classList.toggle("hidden", v !== "city");
    }));
    $("#topicChips").addEventListener("click", (e) => { if (e.target.classList.contains("chip")) { $("#searchForm").topic.value = e.target.textContent; onSearch(); } });
    $("#resultsList").addEventListener("click", (e) => {
      const r = e.target.closest("[data-reg]"), a = e.target.closest("[data-ask]");
      if (r) openRegister(state.events[+r.dataset.reg]);
      if (a) { const ev = state.events[+a.dataset.ask]; $("#chat").classList.remove("hidden"); ask(`Tell me more about "${ev.title}". Who is it for and what should I know before I register?`); }
    });
    $("#regSubmit").addEventListener("click", () => {
      if (!$("#regName").value.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test($("#regEmail").value)) { $("#regDone").textContent = "Enter a name and a valid email."; return; }
      $("#regDone").textContent = "Practice registration done. With a real event, this is the organizer's own page."; });
    $("#chatFab").addEventListener("click", () => $("#chat").classList.toggle("hidden"));
    $("#chatClose").addEventListener("click", () => $("#chat").classList.add("hidden"));
    $("#chatForm").addEventListener("submit", (e) => { e.preventDefault(); const q = e.target.q.value.trim(); e.target.q.value = ""; ask(q); });
    $("#btnExplain").addEventListener("click", () => $("#explain").classList.toggle("open"));
    $("#closeExplain").addEventListener("click", () => $("#explain").classList.remove("open"));
    $("#btnSettings").addEventListener("click", openSettings);
    $("#btnLogout").addEventListener("click", async () => { await Api.logout(); $("#dlgSettings").close(); logoutLocal(); toast("Logged out"); });
    $("#btnDelete").addEventListener("click", () => { $("#dlgSettings").close(); $("#delPw").value = ""; $("#delMsg").textContent = ""; $("#dlgDelete").showModal(); });
    $("#delConfirm").addEventListener("click", async () => {
      try { await Api.deleteAccount($("#delPw").value); $("#dlgDelete").close(); logoutLocal(); setAuthMode("signup"); toast("Your account was deleted"); }
      catch (err) { $("#delMsg").textContent = err.message; } });
    $("#setServerSave").addEventListener("click", async () => { Api.setServer($("#setServer").value.trim()); $("#setMsg").className = "msg ok"; $("#setMsg").textContent = "Saved. Reloading…"; setTimeout(() => location.reload(), 600); });
    $("#setKeysSave").addEventListener("click", async () => {
      try { await Api.settings({ claude: $("#setClaude").value.trim(), ticketmaster: $("#setTm").value.trim() }); $("#setMsg").className = "msg ok"; $("#setMsg").textContent = "Saved. Reloading…"; setTimeout(() => location.reload(), 600); }
      catch (err) { $("#setMsg").className = "msg"; $("#setMsg").textContent = err.message; } });
    $("#dlgReport").addEventListener("close", async () => {
      if ($("#dlgReport").returnValue !== "send") return;
      await Api.report({ kind: "chat", reason: $("#repReason").value, note: $("#repNote").value, content: state.reportText.slice(0, 2000) });
      $("#repNote").value = ""; toast("Thanks. Your report was sent.");
    });
    boot().catch((e) => { document.body.insertAdjacentHTML("afterbegin", `<p class="msg">Could not start: ${esc(e.message)}</p>`); });
  });
})();
