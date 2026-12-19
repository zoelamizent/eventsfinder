/* Topic safety check. Same rules as server/safety.py (both read data/blocked-topics.json). */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.AmiSafety = factory();
})(typeof self !== "undefined" ? self : this, function () {
  const LEET = { "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s" };
  function clean(text) {
    let t = String(text || "").toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "");
    t = t.replace(/[013457@$]/g, (c) => LEET[c]);
    return " " + t.replace(/[^a-z+ ]+/g, " ").replace(/\s+/g, " ").trim() + " ";
  }
  function check(text, rules) {
    const original = String(text || "");
    if (/18\s*\+|21\s*\+/.test(original)) return { allowed: false, term: "18+", message: rules.message };
    let t = clean(original);
    for (const p of rules.allowedPhrases) t = t.split(" " + p + " ").join(" ");
    for (const w of rules.words) {
      if (t.includes(" " + w + " ")) return { allowed: false, term: w, message: rules.message };
    }
    const squashed = t.replace(/[^a-z]/g, "");
    for (const w of rules.squashed) {
      if (squashed.includes(w)) return { allowed: false, term: w, message: rules.message };
    }
    return { allowed: true };
  }
  return { check, clean };
});
