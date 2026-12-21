"""App users: who may use the tool. Created by an admin, never by the users themselves.

Stored in the same database as the processing log (table `app_user`). Today users are
managed with `scripts/manage_users.py`; a future admin page calls the same UserStore
methods. Usernames are the stable key written to the log (`processed_by`, `exported_by`),
so they are never renamed: change the display name instead, or disable the user.
"""
import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, String, Table, func, insert, select, update
from sqlalchemy.engine import Engine

from .db import metadata

ROLES = ("user", "admin")
_USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{1,29}$")

app_user = Table(
    "app_user", metadata,
    Column("id", Integer, primary_key=True),
    Column("username", String(30), nullable=False, unique=True),   # lower case, the log key
    Column("display_name", String(100), nullable=False),
    Column("role", String(20), nullable=False, default="user"),     # user | admin
    Column("active", Boolean, nullable=False, default=True),
    Column("created_at", DateTime, nullable=False),
    Column("created_by", String(30)),
    Column("last_login_at", DateTime),
    Column("password_hash", String(200)),   # reserved: passwords are not used yet
)


class UserError(ValueError):
    """Bad input for a user change; the message is safe to show."""


@dataclass(frozen=True)
class User:
    username: str
    display_name: str
    role: str
    active: bool
    created_at: datetime
    created_by: str | None
    last_login_at: datetime | None

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def normalise_username(username: str) -> str:
    return (username or "").strip().lower()


def _user(row) -> User:
    return User(row.username, row.display_name, row.role, bool(row.active), row.created_at,
                row.created_by, row.last_login_at)


class UserStore:
    def __init__(self, engine: Engine):
        self.engine = engine
        metadata.create_all(engine, tables=[app_user])

    # ---- reading ----

    def get(self, username: str) -> User | None:
        with self.engine.connect() as c:
            row = c.execute(select(app_user).where(app_user.c.username == normalise_username(username))).first()
        return _user(row) if row else None

    def login(self, username: str) -> User | None:
        """The active user with this username (any letter case), or None. Records the login time."""
        u = self.get(username)
        if not u or not u.active:
            return None
        with self.engine.begin() as c:
            c.execute(update(app_user).where(app_user.c.username == u.username).values(last_login_at=datetime.now()))
        return u

    def list(self, include_inactive: bool = True) -> list[User]:
        q = select(app_user).order_by(app_user.c.username)
        if not include_inactive:
            q = q.where(app_user.c.active.is_(True))
        with self.engine.connect() as c:
            return [_user(r) for r in c.execute(q)]

    def count(self) -> int:
        with self.engine.connect() as c:
            return c.execute(select(func.count()).select_from(app_user)).scalar_one()

    # ---- changes (admin only) ----

    def add(self, username: str, display_name: str, role: str = "user", created_by: str | None = None) -> User:
        name = normalise_username(username)
        if not _USERNAME.match(name):
            raise UserError("Username must be 2-30 characters: letters, digits, '.', '_' or '-', "
                            "starting with a letter or digit.")
        if not (display_name or "").strip():
            raise UserError("Display name is required.")
        self._check_role(role)
        if self.get(name):
            raise UserError(f"Username '{name}' already exists.")
        with self.engine.begin() as c:
            c.execute(insert(app_user).values(username=name, display_name=display_name.strip(), role=role,
                                              active=True, created_at=datetime.now(), created_by=created_by))
        return self.get(name)

    def set_active(self, username: str, active: bool) -> User:
        return self._update(username, active=active)

    def set_display_name(self, username: str, display_name: str) -> User:
        if not (display_name or "").strip():
            raise UserError("Display name is required.")
        return self._update(username, display_name=display_name.strip())

    def set_role(self, username: str, role: str) -> User:
        self._check_role(role)
        return self._update(username, role=role)

    def _update(self, username: str, **values) -> User:
        name = normalise_username(username)
        with self.engine.begin() as c:
            if not c.execute(update(app_user).where(app_user.c.username == name).values(**values)).rowcount:
                raise UserError(f"No user '{name}'.")
        return self.get(name)

    @staticmethod
    def _check_role(role: str) -> None:
        if role not in ROLES:
            raise UserError(f"Role must be one of: {', '.join(ROLES)}.")
