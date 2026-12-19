const test = require("node:test"), assert = require("node:assert");
const fs = require("fs"), path = require("path");
const W = path.join(__dirname, "..", "web");
const Safety = require(path.join(W, "js/safety.js")), TZ = require(path.join(W, "js/tz.js")), Demo = require(path.join(W, "js/demo.js"));
const rules = JSON.parse(fs.readFileSync(path.join(W, "data/blocked-topics.json")));
const data = JSON.parse(fs.readFileSync(path.join(W, "data/sample-events.json")));
const places = JSON.parse(fs.readFileSync(path.join(W, "data/places.json")));
const cases = JSON.parse(fs.readFileSync(path.join(__dirname, "safety_cases.json")));
const NOW = new Date("2026-12-07T15:00:00Z");

test("safety allows everyday topics", () => { for (const t of cases.allowed) assert.ok(Safety.check(t, rules).allowed, t); });
test("safety blocks adult topics", () => { for (const t of cases.blocked) assert.ok(!Safety.check(t, rules).allowed, t); });
test("zoned time converts with daylight saving", () => {
  assert.equal(TZ.zonedToUtc(2027, 1, 14, 18, 30, "America/Chicago").toISOString(), "2027-01-15T00:30:00.000Z");
  assert.equal(TZ.zonedToUtc(2027, 7, 14, 18, 30, "America/Chicago").toISOString(), "2027-07-14T23:30:00.000Z");
  assert.equal(TZ.zonedToUtc(2027, 7, 14, 9, 0, "America/Phoenix").toISOString(), "2027-07-14T16:00:00.000Z");
});
test("describe shows event zone and viewer time", () => {
  const d = TZ.describe({ start: "2027-01-15T00:30:00Z", end: "2027-01-15T02:30:00Z", timezone: "America/Chicago" }, "America/New_York");
  assert.match(d.main, /Thu, Jan 14, 2027 · 6:30 PM–8:30 PM CST/); assert.match(d.yours, /7:30 PM EST/);
});
test("search by ZIP finds that city's events in date order", () => {
  const r = Demo.search({ place: { type: "zip", zip: "78701" }, topic: "", days: 90 }, data, places, rules, NOW);
  assert.ok(r.events.length >= 3); assert.ok(r.events.every((e) => e.city === "Austin"));
  for (let i = 1; i < r.events.length; i++) assert.ok(r.events[i - 1].start <= r.events[i].start);
});
test("every city has a DevFest; topic search finds it", () => {
  const r = Demo.search({ place: { type: "city", city: "seattle", state: "wa" }, topic: "dev fest", days: 90 }, data, places, rules, NOW);
  assert.equal(r.events.length, 1); assert.match(r.events[0].title, /DevFest/);
});
test("free only and online", () => {
  const r = Demo.search({ place: { type: "online" }, topic: "", days: 90, freeOnly: true }, data, places, rules, NOW);
  assert.ok(r.events.length > 0 && r.events.every((e) => e.online && e.cost.free && e.cost.label === "Free"));
});
test("blocked topic returns no events", () => {
  const r = Demo.search({ place: { type: "online" }, topic: "xxx", days: 90 }, data, places, rules, NOW);
  assert.ok(r.blocked); assert.equal(r.events.length, 0);
});
test("bad ZIP is rejected and unknown ZIP falls back to online", () => {
  assert.ok(Demo.search({ place: { type: "zip", zip: "12" }, topic: "" }, data, places, rules, NOW).error);
  const r = Demo.search({ place: { type: "zip", zip: "99999" }, topic: "", days: 90 }, data, places, rules, NOW);
  assert.ok(r.place.unknown && r.events.every((e) => e.online));
});
test("chat answers about the list", () => {
  const r = Demo.search({ place: { type: "zip", zip: "10001" }, topic: "", days: 90 }, data, places, rules, NOW);
  assert.match(Demo.chat("which are free?", { events: r.events }, rules).reply, /free event/);
  assert.match(Demo.chat("what is a devfest", { events: [] }, rules).reply, /developer festival/);
  assert.match(Demo.chat("any porn events", { events: r.events }, rules).reply, /aren't allowed/);
});
