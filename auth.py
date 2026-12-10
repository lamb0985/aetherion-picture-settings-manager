"""Environment-configured HTTP Basic authentication for APSM."""
import os
import hmac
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
