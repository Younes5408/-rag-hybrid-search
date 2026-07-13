import json
from dataclasses import dataclass

from rag.auth.security import verify_password

# precomputed bcrypt hash of a throwaway string — verified against on the
# unknown-user path so its response time matches the known-user path
# (otherwise response timing enumerates usernames)
_DUMMY_HASH = "$2b$12$HDMHU0s8B5ZC9mDN0IlsDe417livLQRm2ZP9dqBT16d788TXjmQpu"


@dataclass(frozen=True)
class SeededUser:
    username: str
    password_hash: str


class UserStore:
    def __init__(self, users: list[SeededUser]) -> None:
        self._by_name = {u.username: u for u in users}
        if len(self._by_name) != len(users):
            seen: set[str] = set()
            dupes = {u.username for u in users if u.username in seen or seen.add(u.username)}
            raise ValueError(f"duplicate usernames in user seed: {sorted(dupes)}")

    @classmethod
    def from_json(cls, raw: str) -> "UserStore":
        data = json.loads(raw or "[]")
        users = [
            SeededUser(username=u["username"], password_hash=u["password_hash"])
            for u in data
        ]
        return cls(users)

    def authenticate(self, username: str, password: str) -> SeededUser | None:
        user = self._by_name.get(username)
        if user is None:
            verify_password(password, _DUMMY_HASH)
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user
