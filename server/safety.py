"""Topic safety check. Mirrors web/js/safety.js; both read web/data/blocked-topics.json."""
import json, re, unicodedata
from .config import DATA

RULES = json.loads((DATA / "blocked-topics.json").read_text())
LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})


def clean(text):
    t = unicodedata.normalize("NFKD", str(text or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).translate(LEET)
    t = re.sub(r"[^a-z+ ]+", " ", t)
    return " " + re.sub(r"\s+", " ", t).strip() + " "


def check(text, rules=RULES):
    original = str(text or "")
    if re.search(r"18\s*\+|21\s*\+", original):
        return {"allowed": False, "term": "18+", "message": rules["message"]}
    t = clean(original)
    for p in rules["allowedPhrases"]:
        t = t.replace(" " + p + " ", " ")
    for w in rules["words"]:
        if " " + w + " " in t:
            return {"allowed": False, "term": w, "message": rules["message"]}
    squashed = re.sub(r"[^a-z]", "", t)
    for w in rules["squashed"]:
        if w in squashed:
            return {"allowed": False, "term": w, "message": rules["message"]}
    return {"allowed": True}
