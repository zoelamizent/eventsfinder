/* One place that talks to "the backend". Two backends:
   server  – our Python server (desktop app, phone browser, or a cloud server the mobile app points to)
   device  – no server: accounts and sample events stay on this device (works offline in class) */
(function () {
  const cfg = window.AMI_CONFIG || { platform: "web", serverUrl: "" };
  const LS = { get: (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
               set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
               del: (k) => { try { localStorage.removeItem(k); } catch (e) {} } };
  const Api = { cfg, mode: "device", base: "", status: null, data: null, LS };

  async function http(method, path, body) {
    const headers = { "Content-Type": "application/json" };
    const tok = LS.get("ami.token", null);
    if (tok) headers.Authorization = "Bearer " + tok;
    const ctl = new AbortController(); const timer = setTimeout(() => ctl.abort(), 60000);
    let r;
    try { r = await fetch(Api.base + path, { method, headers, body: body ? JSON.stringify(body) : undefined, signal: ctl.signal }); }
    catch (e) { throw new Error("Can't reach the server. Check the Server URL in Settings and your internet connection."); }
    finally { clearTimeout(timer); }
    let j = {}; try { j = await r.json(); } catch (e) {}
    if (!r.ok) { const err = new Error(j.error || ("Server error " + r.status)); err.status = r.status; throw err; }
    return j;
  }

  Api.init = async function () {
    const stored = LS.get("ami.serverUrl", null);
    let base = stored !== null ? stored : cfg.serverUrl;
    const served = cfg.platform === "web" || cfg.platform === "desktop";
    if (served && !base) base = "";              // same server that served this page
    else if (!base) base = null;                  // mobile with no server: device mode
    if (base !== null) {
      Api.base = String(base).replace(/\/+$/, "");
      try { Api.status = await http("GET", "/api/status"); Api.mode = "server"; }
      catch (e) { Api.mode = "device"; Api.serverError = e.message; }
    }
    const [ev, pl, rules] = await Promise.all(["data/sample-events.json", "data/places.json", "data/blocked-topics.json"]
      .map((u) => fetch(u).then((r) => r.json())));
    Api.data = { events: ev, places: pl, rules };
    return Api;
  };
  Api.liveSources = function () {
    if (Api.mode !== "server" || !Api.status) return [];
    return Object.entries(Api.status.sources || {}).filter(([k, v]) => v && k !== "sample").map(([k]) => k);
  };
  Api.chatIsAI = () => Api.mode === "server" && !!(Api.status && Api.status.sources && Api.status.sources.claude);

  /* ---------- accounts ---------- */
  async function hashPw(pw, salt) {
    if (window.crypto && crypto.subtle) {
      const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(pw), "PBKDF2", false, ["deriveBits"]);
      const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: new TextEncoder().encode(salt), iterations: 120000 }, key, 256);
      return Array.from(new Uint8Array(bits)).map((b) => b.toString(16).padStart(2, "0")).join("");
    }
    let h = 2166136261; for (const c of salt + pw) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619) >>> 0; } return "fnv" + h;
  }
  function validate(name, email, pw, agree, signup) {
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return "Please enter a valid email address.";
    if (String(pw).length < 8) return "Password must be at least 8 characters.";
    if (signup && !String(name).trim()) return "Please enter your name.";
    if (signup && !agree) return "Please confirm you are 13 or older and agree to the privacy policy.";
    return "";
  }
  Api.signup = async function (name, email, pw, agree) {
    email = String(email).trim().toLowerCase();
    const bad = validate(name, email, pw, agree, true); if (bad) throw new Error(bad);
    if (Api.mode === "server") { const j = await http("POST", "/api/signup", { name, email, password: pw, agree: !!agree }); LS.set("ami.token", j.token); return j.user; }
    const users = LS.get("ami.users", {});
    if (users[email]) throw new Error("An account with this email already exists on this device. Log in instead.");
    const salt = Math.random().toString(36).slice(2);
    users[email] = { name: String(name).trim(), salt, hash: await hashPw(pw, salt), created: new Date().toISOString() };
    LS.set("ami.users", users); LS.set("ami.deviceUser", email);
    return { name: users[email].name, email };
  };
  Api.login = async function (email, pw) {
    email = String(email).trim().toLowerCase();
    const bad = validate("", email, pw, true, false); if (bad) throw new Error(bad);
    if (Api.mode === "server") { const j = await http("POST", "/api/login", { email, password: pw }); LS.set("ami.token", j.token); return j.user; }
    const u = LS.get("ami.users", {})[email];
    if (!u || (await hashPw(pw, u.salt)) !== u.hash) throw new Error("Email or password is not right.");
    LS.set("ami.deviceUser", email); return { name: u.name, email };
  };
  Api.me = async function () {
    if (Api.mode === "server") { if (!LS.get("ami.token", null)) return null; try { return (await http("GET", "/api/me")).user; } catch (e) { return null; } }
    const email = LS.get("ami.deviceUser", null); const u = email && LS.get("ami.users", {})[email];
    return u ? { name: u.name, email } : null;
  };
  Api.logout = async function () {
    if (Api.mode === "server") { try { await http("POST", "/api/logout"); } catch (e) {} LS.del("ami.token"); }
    LS.del("ami.deviceUser");
  };
  Api.deleteAccount = async function (pw) {
    if (Api.mode === "server") { await http("POST", "/api/account/delete", { password: pw }); LS.del("ami.token"); return; }
    const email = LS.get("ami.deviceUser", null), users = LS.get("ami.users", {}), u = users[email];
    if (!u || (await hashPw(pw, u.salt)) !== u.hash) throw new Error("Password is not right.");
    delete users[email]; LS.set("ami.users", users); LS.del("ami.deviceUser"); LS.del("ami.applied"); LS.del("ami.chatConsent");
  };

  /* ---------- events, chat, reports ---------- */
  Api.search = async function (params) {
    if (Api.mode === "server" && params.source === "live") return http("POST", "/api/search", params);
    const r = AmiDemo.search(params, Api.data.events, Api.data.places, Api.data.rules, new Date());
    if (Api.mode === "device") r.trace.unshift({ step: "Ran on this device", detail: "No server connected, so the app used its built-in sample events" });
    return r;
  };
  Api.chat = async function (message, ctx) {
    if (Api.chatIsAI()) return http("POST", "/api/chat", { message, context: ctx });
    return AmiDemo.chat(message, ctx, Api.data.rules);
  };
  Api.report = async function (report) {
    if (Api.mode === "server") { try { return await http("POST", "/api/report", report); } catch (e) {} }
    const list = LS.get("ami.reports", []); list.push(Object.assign({ at: new Date().toISOString() }, report)); LS.set("ami.reports", list.slice(-50));
    return { ok: true, stored: "device" };
  };
  Api.settings = (body) => http(body ? "POST" : "GET", "/api/settings", body);
  Api.setServer = function (url) { if (url) LS.set("ami.serverUrl", url); else LS.del("ami.serverUrl"); };

  Api.openExternal = async function (url) {
    if (!/^https:\/\//i.test(url)) return;
    const cap = window.Capacitor;
    if (cap && cap.isNativePlatform && cap.isNativePlatform()) {
      // The @capacitor/browser plugin opens the page in Safari View Controller / Chrome Custom Tabs.
      try { if (cap.Plugins && cap.Plugins.Browser) { await cap.Plugins.Browser.open({ url }); return; } } catch (e) {}
      try { if (cap.registerPlugin) { await cap.registerPlugin("Browser").open({ url }); return; } } catch (e) {}
      try { if (cap.nativePromise) { await cap.nativePromise("Browser", "open", { url }); return; } } catch (e) {}
    }
    if (cfg.platform === "desktop") { try { await http("POST", "/api/open", { url }); return; } catch (e) {} }
    window.open(url, "_blank", "noopener");
  };
  window.AmiApi = Api;
})();
