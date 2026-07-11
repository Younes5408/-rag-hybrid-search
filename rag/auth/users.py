import json
from dataclasses import dataclass

from rag.auth.security import verify_password


@dataclass(frozen=True)
class SeededUser:
    username: str
    password_hash: str


class UserStore:
    def __init__(self, users: list[SeededUser]) -> None:
        self._by_name = {u.username: u for u in users}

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
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user
