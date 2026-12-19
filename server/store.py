"""Accounts in SQLite. Passwords are hashed with scrypt; sessions are random tokens (30 days)."""
import hashlib, hmac, secrets, sqlite3, threading, time
from .config import DB_PATH

_lock = threading.Lock()
SESSION_DAYS = 30


def _db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript("""
      CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
        salt BLOB NOT NULL, pw BLOB NOT NULL, created REAL NOT NULL);
      CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires REAL NOT NULL);
      CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, reason TEXT, note TEXT,
        content TEXT, created REAL NOT NULL);""")
    return con


_con = None


def con():
    global _con
    if _con is None:
        _con = _db()
    return _con


def reset_for_tests():
    global _con
    _con = None


def _hash(pw, salt):
    return hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def _tok(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_user(name, email, pw):
    salt = secrets.token_bytes(16)
    with _lock:
        try:
            cur = con().execute("INSERT INTO users(email,name,salt,pw,created) VALUES(?,?,?,?,?)",
                                (email, name, salt, _hash(pw, salt), time.time()))
            con().commit()
        except sqlite3.IntegrityError:
            return None
    return cur.lastrowid


def verify(email, pw):
    row = con().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not row:
        _hash(pw, b"0" * 16)        # same work either way, so timing doesn't reveal accounts
        return None
    return row if hmac.compare_digest(_hash(pw, row["salt"]), row["pw"]) else None


def new_session(user_id):
    token = secrets.token_urlsafe(32)
    with _lock:
        con().execute("INSERT INTO sessions VALUES(?,?,?)", (_tok(token), user_id, time.time() + SESSION_DAYS * 86400))
        con().commit()
    return token


def user_for(token):
    if not token:
        return None
    row = con().execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>?",
                        (_tok(token), time.time())).fetchone()
    return row


def end_session(token):
    with _lock:
        con().execute("DELETE FROM sessions WHERE token_hash=?", (_tok(token),))
        con().commit()


def delete_user(user_id):
    with _lock:
        con().execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        con().execute("UPDATE reports SET user_id=NULL WHERE user_id=?", (user_id,))
        con().execute("DELETE FROM users WHERE id=?", (user_id,))
        con().commit()


def add_report(user_id, kind, reason, note, content):
    with _lock:
        con().execute("INSERT INTO reports(user_id,kind,reason,note,content,created) VALUES(?,?,?,?,?,?)",
                      (user_id, kind[:30], reason[:100], note[:300], content[:2000], time.time()))
        con().commit()
