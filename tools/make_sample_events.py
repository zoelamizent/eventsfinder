"""Builds web/data/sample-events.json: fictional practice events.

Dates are stored as day offsets from "today" so the sample list never goes stale.
Every organizer, venue and event here is made up for teaching.
"""
import json, random, pathlib

random.seed(26)
CITIES = [
    ("New York", "NY", "10001", "America/New_York"), ("San Francisco", "CA", "94103", "America/Los_Angeles"),
    ("Austin", "TX", "78701", "America/Chicago"), ("Chicago", "IL", "60601", "America/Chicago"),
    ("Seattle", "WA", "98101", "America/Los_Angeles"), ("Atlanta", "GA", "30303", "America/New_York"),
    ("Boston", "MA", "02108", "America/New_York"), ("Denver", "CO", "80202", "America/Denver"),
    ("Phoenix", "AZ", "85004", "America/Phoenix"),
]
VENUES = ["Riverside Innovation Hub", "Maple Street Library, Room 2", "Northgate Convention Center", "Brightline Coworking",
          "City College Tech Hall", "Harborview Hotel Ballroom", "Foundry Makerspace", "Civic Center Hall B"]
# (title pattern, organizer pattern, theme, topics, kind, start, minutes, cost)
TEMPLATES = [
    ("{city} DevFest {year}", "{city} Developer Community", "Building with AI, Android, Cloud and Web: talks, codelabs and demos",
     ["devfest", "ai", "android", "cloud", "web development"], "DevFest", "09:00", 480, ("paid", 25)),
    ("AI Builders Night", "{city} AI Builders", "Hands-on demos: building assistants with large language models",
     ["ai", "machine learning", "llm"], "Meetup", "18:30", 150, ("free", 0)),
    ("Python Coding Circle", "Py{short} User Group", "Beginner-friendly Python practice in small groups",
     ["python", "coding", "beginners"], "Coding group", "18:00", 120, ("free", 0)),
    ("Cloud & DevOps Summit", "Northstar Tech Events", "Kubernetes, platform engineering and cost control",
     ["cloud", "devops", "kubernetes"], "Conference", "08:30", 540, ("paid", 149)),
    ("Women Who Code Breakfast", "{city} Tech Collective", "Career stories and mentoring for developers",
     ["career", "diversity", "coding"], "Meetup", "08:00", 90, ("free", 0)),
    ("Cybersecurity Essentials Workshop", "SecureStart Academy", "Phishing, passwords and incident basics for small teams",
     ["cybersecurity", "security"], "Workshop", "13:00", 180, ("paid", 45)),
    ("Legal Tech & AI Seminar", "{state} Lawyers Technology Forum", "Using AI tools ethically in legal practice (CLE credit available)",
     ["legal", "law", "ai", "legal tech"], "Seminar", "12:00", 120, ("paid", 60)),
    ("Data Science Lightning Talks", "{city} Data Folks", "Five-minute talks on dashboards, forecasting and data cleaning",
     ["data science", "analytics", "data"], "Meetup", "18:00", 120, ("free", 0)),
    ("Startup Pitch Practice", "LaunchPad {city}", "Founders practise pitches and get feedback from mentors",
     ["startups", "entrepreneurship", "business"], "Meetup", "17:30", 150, ("paid", 10)),
    ("Healthcare Innovation Forum", "MedTech Bridge", "Digital health, patient data privacy and AI in clinics",
     ["healthcare", "health tech", "ai"], "Conference", "09:00", 420, ("paid", 99)),
    ("UX Design Critique Night", "{city} UX Circle", "Bring a screen, get kind and useful design feedback",
     ["design", "ux", "product"], "Meetup", "18:30", 120, ("free", 0)),
    ("Web Dev Study Jam: JavaScript", "Code Commons {city}", "Build a small web app with modern JavaScript",
     ["web development", "javascript", "coding"], "Workshop", "10:00", 240, ("free", 0)),
    ("Climate Tech Meetup", "GreenGrid Network", "Software for energy, transport and sustainability",
     ["climate", "sustainability", "energy"], "Meetup", "18:00", 120, ("free", 0)),
    ("Small Business Finance Clinic", "{city} Business Library", "Bookkeeping, taxes and cash flow for new owners",
     ["finance", "small business", "business"], "Seminar", "11:00", 90, ("free", 0)),
]
ONLINE = [
    ("Global AI Agents Conference (online)", "OpenAgents Forum", "Designing safe, useful AI agents",
     ["ai", "agents", "llm"], "Conference", "11:00", 360, ("paid", 79), "America/New_York"),
    ("Remote Rust Coding Dojo", "Rustaceans Online", "Pair-programming katas in Rust",
     ["rust", "coding"], "Coding group", "19:00", 120, ("free", 0), "America/Los_Angeles"),
    ("Intro to Contract Law for Founders (webinar)", "Founders Legal Basics", "Contracts, IP and hiring: what founders should know",
     ["legal", "law", "startups"], "Seminar", "12:00", 60, ("free", 0), "America/Chicago"),
    ("Accessibility Testing Live", "A11y Practice Lab", "Testing websites with screen readers and keyboard only",
     ["accessibility", "web development", "testing"], "Workshop", "14:00", 120, ("paid", 15), "America/New_York"),
    ("Teachers' AI Classroom Hour", "EdTech Commons", "Practical AI activities for middle and high school classes",
     ["education", "ai", "teaching"], "Meetup", "16:00", 60, ("free", 0), "America/Denver"),
]
SHORT = {"New York": "NYC", "San Francisco": "SF", "Austin": "ATX", "Chicago": "CHI", "Seattle": "SEA",
         "Atlanta": "ATL", "Boston": "BOS", "Denver": "DEN", "Phoenix": "PHX"}
STATE = {"NY": "New York", "CA": "California", "TX": "Texas", "IL": "Illinois", "WA": "Washington",
         "GA": "Georgia", "MA": "Massachusetts", "CO": "Colorado", "AZ": "Arizona"}

def cost(c):
    kind, amt = c
    return {"free": True, "amount": 0, "currency": "USD"} if kind == "free" else {"free": False, "amount": amt, "currency": "USD"}

events, n = [], 0
for ci, (city, st, z, tz) in enumerate(CITIES):
    picks = random.sample(range(len(TEMPLATES)), 6)
    if 0 not in picks:
        picks[0] = 0  # every city gets a DevFest
    for k, ti in enumerate(sorted(picks)):
        t = TEMPLATES[ti]; n += 1
        fill = dict(city=city, short=SHORT[city], state=STATE[st], year=2027)
        events.append({
            "id": f"S{n:03d}", "title": t[0].format(**fill), "organizer": t[1].format(**fill), "theme": t[2],
            "topics": t[3], "kind": t[4], "dayOffset": 2 + (ci * 3 + k * 9) % 85, "startLocal": t[5], "minutes": t[6],
            "timezone": tz, "online": False, "venue": random.choice(VENUES), "city": city, "state": st, "zip": z,
            "cost": cost(t[7]), "source": "sample"})
for i, t in enumerate(ONLINE):
    n += 1
    events.append({"id": f"S{n:03d}", "title": t[0], "organizer": t[1], "theme": t[2], "topics": t[3], "kind": t[4],
                   "dayOffset": 4 + i * 11, "startLocal": t[5], "minutes": t[6], "timezone": t[8], "online": True,
                   "venue": "Online", "city": "", "state": "", "zip": "", "cost": cost(t[7]), "source": "sample"})
out = pathlib.Path(__file__).resolve().parents[1] / "web" / "data" / "sample-events.json"
out.write_text(json.dumps({"note": "Fictional practice events for teaching. Not real.", "events": events}, indent=1))
print(len(events), "sample events ->", out)
