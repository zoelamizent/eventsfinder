"""Paths and settings. Keys come from environment variables (cloud) or, in the desktop app,
from a small config file in the user's home folder."""
import json, os, sys, pathlib

if getattr(sys, "_MEIPASS", None):            # inside the PyInstaller .exe
    ROOT = pathlib.Path(sys._MEIPASS)
else:
    ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DATA = WEB / "data"
DESKTOP = os.environ.get("AMI_DESKTOP") == "1"
HOME = pathlib.Path(os.environ.get("AMI_HOME", pathlib.Path.home() / ".ami_events"))
CONFIG_FILE = HOME / "config.json"
DB_PATH = pathlib.Path(os.environ.get("AMI_DB", HOME / "ami_events.db"))
MODEL = os.environ.get("AMI_MODEL", "claude-sonnet-5-5")
FAST_MODEL = os.environ.get("AMI_FAST_MODEL", "claude-haiku-5-5")
OPEN_DATA = os.environ.get("AMI_OPEN_DATA", "1") != "0"     # confs.tech (no key needed)
ALLOWED_ORIGINS = [o.strip() for o in os.environ.get(
    "ALLOWED_ORIGINS", "capacitor://localhost,https://localhost,http://localhost,ionic://localhost").split(",") if o.strip()]


def _file():
    try:
        return json.loads(CONFIG_FILE.read_text())
    except (OSError, ValueError):
        return {}


def key(name):
    """name: 'claude' or 'ticketmaster'."""
    env = {"claude": "ANTHROPIC_API_KEY", "ticketmaster": "TICKETMASTER_API_KEY"}[name]
    if os.environ.get(env):
        return os.environ[env].strip()
    return _file().get(name, "").strip() if DESKTOP else ""


def save_keys(values):
    data = _file()
    for k in ("claude", "ticketmaster"):
        if values.get(k):
            data[k] = values[k].strip()
    HOME.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(data))
    try:
        os.chmod(CONFIG_FILE, 0o600)
    except OSError:
        pass


def masked(v):
    return (v[:7] + "…" + v[-4:]) if v and len(v) > 12 else ("set" if v else "")
