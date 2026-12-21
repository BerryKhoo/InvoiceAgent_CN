"""Create and manage app users (admin only). Uses LOG_DB_URL from .env.

Run from the project folder, e.g. on Windows:
    .venv\\Scripts\\python scripts\\manage_users.py add ali "Ali Ahmad"
    .venv\\Scripts\\python scripts\\manage_users.py add zz "Zong Zheng" --admin
    .venv\\Scripts\\python scripts\\manage_users.py list
    .venv\\Scripts\\python scripts\\manage_users.py disable ali
    .venv\\Scripts\\python scripts\\manage_users.py enable ali
    .venv\\Scripts\\python scripts\\manage_users.py rename ali "Ali bin Ahmad"
    .venv\\Scripts\\python scripts\\manage_users.py role ali admin
"""
import argparse
import getpass
import sys

from invoice_extractor.config import settings
from invoice_extractor.db import ProcessingLog
from invoice_extractor.users import ROLES, UserError, UserStore


def _fmt(d):
    return d.strftime("%d/%m/%Y %H:%M") if d else "-"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Manage app users.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="create a user")
    a.add_argument("username")
    a.add_argument("display_name")
    a.add_argument("--admin", action="store_true", help="make this user an admin")
    sub.add_parser("list", help="show all users")
    for cmd in ("disable", "enable"):
        sub.add_parser(cmd, help=f"{cmd} a user").add_argument("username")
    r = sub.add_parser("rename", help="change a user's display name (the username stays)")
    r.add_argument("username")
    r.add_argument("display_name")
    ro = sub.add_parser("role", help="change a user's role")
    ro.add_argument("username")
    ro.add_argument("role", choices=ROLES)
    args = p.parse_args(argv)

    store = UserStore(ProcessingLog(settings.log_db_url).engine)
    try:
        if args.cmd == "add":
            u = store.add(args.username, args.display_name, "admin" if args.admin else "user",
                          created_by=f"script:{getpass.getuser()}")
            print(f"Created '{u.username}' ({u.display_name}, {u.role}).")
        elif args.cmd == "list":
            users = store.list()
            if not users:
                print("No users yet. Add one with: manage_users.py add <username> \"<Display Name>\"")
            for u in users:
                print(f"{u.username:<20} {u.display_name:<28} {u.role:<6} "
                      f"{'active' if u.active else 'DISABLED':<9} last login {_fmt(u.last_login_at)}")
        elif args.cmd in ("disable", "enable"):
            u = store.set_active(args.username, args.cmd == "enable")
            print(f"'{u.username}' is now {'active' if u.active else 'disabled'}.")
        elif args.cmd == "rename":
            u = store.set_display_name(args.username, args.display_name)
            print(f"'{u.username}' is now shown as {u.display_name}.")
        elif args.cmd == "role":
            u = store.set_role(args.username, args.role)
            print(f"'{u.username}' is now {u.role}.")
    except UserError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
