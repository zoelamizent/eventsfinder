# Ami Events Finder

Find conferences, DevFests, meetups, coding groups, workshops and seminars by **ZIP code**, **city and state**, or **online**, on any everyday legal topic. Users **sign up** to see the list. Each event shows **who runs it, the main theme, date and time with time zone (plus your local time), and the cost ("Free" when free)**. **Register** opens the event's own registration page. **Ask Ami** answers questions in plain language. Adult topics are blocked.

One shared app, three versions:

| Folder | What it is | Runs on |
|---|---|---|
| `web/` | The shared app (HTML, CSS, JavaScript). Sample events and safety rules in `web/data/`. | Everywhere |
| `server/` | Python server: accounts, live event sources, Claude chat. Standard library + `anthropic`. | Desktop app, cloud |
| `desktop/` | Desktop app (window via pywebview) and Windows `.exe` build | Windows, macOS, Linux |
| `mobile-ios/` | iPhone/iPad app (Capacitor 8) | Mac with Xcode 26+ |
| `mobile-android/` | Android app (Capacitor 8, target API 36) | Android Studio |
| `docs/` | Store assets, store listing text, class demo script | |

## Quick start

```bash
# Desktop app from source (Python 3.10+)
python -m pip install -r desktop/requirements-desktop.txt
python desktop/desktop.py

# Server only (open http://localhost:8050; add --lan for phones on the same Wi-Fi)
python -m pip install -r requirements.txt
python -m server.app --lan

# iPhone (on a Mac)            # Android (Windows/macOS/Linux)
cd mobile-ios                   cd mobile-android
npm install                     npm install
npm run add                     npm run add
npm run open                    npm run open
```

## Sample mode and live mode

* **Sample mode** (no keys, no internet): 59 fictional practice events in 9 US cities plus online. ZIPs such as 10001, 94103, 78701, 60601, 98101, 30303, 02108, 80202, 85004.
* **Live mode** (server with keys):
  * `ANTHROPIC_API_KEY`: Claude searches the web for events on any topic. The server keeps only events whose link came from the actual search results. Claude also powers the chat.
  * `TICKETMASTER_API_KEY` (free key from developer.ticketmaster.com): Ticketmaster Discovery API events.
  * confs.tech open data (no key): tech conferences from github.com/tech-conferences/conference-data.

Prices that a source doesn't give are shown as "Price on event page", never as "Free".

## Tests (offline)

```bash
python -m unittest discover -s server/tests -t .
node --test tests-web/*.test.js
```

## Notes

* LinkedIn-style scraping is not used. Meetup's API needs a paid Meetup Pro account and Eventbrite has no public event search, so neither is included.
* Copyright – Amizent Tech Services – All Rights Reserved.
