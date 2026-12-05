# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""One-time admin account bootstrap (FR-25).

There is no signup endpoint and no default account ships in the repo --
run this once, on the server, to create the first (or an additional)
admin account.
"""
import argparse
import getpass
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.db.database import SessionLocal
from backend.app.db.models import User
from backend.app.services.auth_service import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", help="Username (prompted if omitted)")
    parser.add_argument("--role", choices=["viewer", "developer"], default="viewer",
                        help="viewer: browse speed records and download Excel/ZIP only (default). "
                             "developer: full control (cameras, calibration, DISKA, settings).")
    args = parser.parse_args()

    username = args.username or input("Username: ").strip()
    if not username:
        print("Username must not be empty.", file=sys.stderr)
        sys.exit(1)

    password = getpass.getpass("Password: ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("Passwords did not match.", file=sys.stderr)
        sys.exit(1)
    if len(password) < 8:
        print("Password must be at least 8 characters.", file=sys.stderr)
        sys.exit(1)

    db = SessionLocal()
    try:
        if db.query(User).filter(User.username == username).first() is not None:
            print(f"A user named '{username}' already exists.", file=sys.stderr)
            sys.exit(1)

        user = User(username=username, password_hash=hash_password(password), role=args.role)
        db.add(user)
        db.commit()
        print(f"Created {args.role} account '{username}'.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
