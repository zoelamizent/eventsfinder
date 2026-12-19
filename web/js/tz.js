/* Time-zone helpers using the browser's built-in Intl time-zone database. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.AmiTZ = factory();
})(typeof self !== "undefined" ? self : this, function () {
  function offsetMinutes(utcMs, tz) {
    const f = new Intl.DateTimeFormat("en-US", { timeZone: tz, hourCycle: "h23", year: "numeric", month: "2-digit",
      day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
    const p = {}; for (const x of f.formatToParts(new Date(utcMs))) p[x.type] = x.value;
    const asUtc = Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour % 24, +p.minute, +p.second);
    return Math.round((asUtc - utcMs) / 60000);
  }
  /* Wall-clock time in a zone -> UTC Date. */
  function zonedToUtc(y, m, d, hh, mm, tz) {
    const guess = Date.UTC(y, m - 1, d, hh, mm);
    let utc = guess - offsetMinutes(guess, tz) * 60000;
    utc = guess - offsetMinutes(utc, tz) * 60000;
    return new Date(utc);
  }
  /* Calendar date (y,m,d) in a zone for "today + days". */
  function dateInZone(now, tz, plusDays) {
    const f = new Intl.DateTimeFormat("en-CA", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit" });
    const [y, m, d] = f.format(now).split("-").map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d + (plusDays || 0)));
    return [dt.getUTCFullYear(), dt.getUTCMonth() + 1, dt.getUTCDate()];
  }
  function shortZone(date, tz) {
    const p = new Intl.DateTimeFormat("en-US", { timeZone: tz, timeZoneName: "short" }).formatToParts(date);
    const z = p.find((x) => x.type === "timeZoneName");
    return z ? z.value : tz;
  }
  function fmt(date, tz, opts) {
    return new Intl.DateTimeFormat("en-US", Object.assign({ timeZone: tz }, opts)).format(date);
  }
  /* Text lines for an event: when it is (event's own zone) and, if different, the viewer's time. */
  function describe(ev, viewerTz) {
    if (!ev.start) {
      const d1 = ev.dateStart, d2 = ev.dateEnd;
      if (!d1) return { main: "Date on the event page", yours: "" };
      const a = new Date(d1 + "T12:00:00Z"), b = d2 ? new Date(d2 + "T12:00:00Z") : null;
      const o = { weekday: "short", month: "short", day: "numeric", year: "numeric" };
      const main = fmt(a, "UTC", o) + (b && d2 !== d1 ? " – " + fmt(b, "UTC", o) : "") + " · times on the event page";
      return { main, yours: "" };
    }
    const s = new Date(ev.start), e = ev.end ? new Date(ev.end) : null;
    const tz = ev.timezone || "UTC";
    const day = fmt(s, tz, { weekday: "short", month: "short", day: "numeric", year: "numeric" });
    const t1 = fmt(s, tz, { hour: "numeric", minute: "2-digit" });
    const t2 = e ? fmt(e, tz, { hour: "numeric", minute: "2-digit" }) : "";
    const main = `${day} · ${t1}${t2 ? "–" + t2 : ""} ${shortZone(s, tz)} (${tz.replace(/_/g, " ")})`;
    let yours = "";
    if (viewerTz && offsetMinutes(s.getTime(), viewerTz) !== offsetMinutes(s.getTime(), tz)) {
      yours = "Your time: " + fmt(s, viewerTz, { weekday: "short", hour: "numeric", minute: "2-digit" }) + " " + shortZone(s, viewerTz);
    }
    return { main, yours };
  }
  return { offsetMinutes, zonedToUtc, dateInZone, shortZone, describe };
});
