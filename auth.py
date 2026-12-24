"""Environment-configured session authentication for APSM."""
import os
import hmac
import secrets
import threading
import time
from dataclasses import dataclass, field

@dataclass(frozen=True)
class AuthConfig:
    required: bool
    username: str = field(repr=False)
    password: str = field(repr=False)

    def matches(self, username, password):
        # Compare both fields without short-circuiting, including non-ASCII input.
        if not isinstance(username,str) or not isinstance(password,str):
            return False
        return (hmac.compare_digest(username.encode("utf-8"),self.username.encode("utf-8"))
                & hmac.compare_digest(password.encode("utf-8"),self.password.encode("utf-8")))

def load_auth(environ=None):
    env=os.environ if environ is None else environ
    flag=env.get("REQUIRE_AUTH","True").strip().lower()
    if flag not in ("true","false"):
        raise ValueError("REQUIRE_AUTH must be True or False")
    user=env.get("AUTH_USER","admin")
    password=env.get("AUTH_PSWD","admin")
    if flag=="true":
        if (not user.strip() or not password.strip() or ":" in user
                or any(ord(c)<32 or ord(c)==127 for c in user+password)):
            raise ValueError("AUTH_USER and AUTH_PSWD must be nonempty and contain no control characters; AUTH_USER cannot contain a colon")
    return AuthConfig(flag=="true",user,password)


SESSION_SECONDS = 12 * 60 * 60
SESSION_COOKIE = "apsm_session"
SESSION_LIMIT = 256

class SessionStore:
    """Bounded, thread-safe opaque sessions for APSM's single Gunicorn worker."""
    def __init__(self):
        self._sessions = {}
        self._lock = threading.Lock()

    def create(self, auth, previous=None):
        now = time.monotonic()
        with self._lock:
            for token, (expiry, config) in list(self._sessions.items()):
                if expiry <= now or config != auth:
                    self._sessions.pop(token, None)
            self._sessions.pop(previous, None)
            while len(self._sessions) >= SESSION_LIMIT:
                self._sessions.pop(next(iter(self._sessions)))
            token = secrets.token_urlsafe(32)
            self._sessions[token] = (now + SESSION_SECONDS, auth)
            return token

    def valid(self, token, auth):
        if not token:
            return False
        with self._lock:
            record = self._sessions.get(token)
            if record and record[0] > time.monotonic() and record[1] == auth:
                return True
            self._sessions.pop(token, None)
            return False

    def revoke(self, token):
        with self._lock:
            self._sessions.pop(token, None)
