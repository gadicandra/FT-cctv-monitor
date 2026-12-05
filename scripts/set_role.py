# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Change the role of an existing account and end its open sessions.

    python scripts/set_role.py --username sheftugm --role viewer
    python scripts/set_role.py --username masaiti --role developer
    python scripts/set_role.py --list
"""
import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.db.database import SessionLocal  # noqa: E402
from backend.app.db.models import User, UserSession  # noqa: E402

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--username")
    parser.add_argument("--role", choices=["viewer", "developer"])
    parser.add_argument("--list", action="store_true", help="show every account and its role")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.list:
            for u in db.query(User).order_by(User.username):
                print(f"{u.username:<24} {u.role}")
            return
        if not args.username or not args.role:
            parser.error("give --username and --role, or --list")
        user = db.query(User).filter(User.username == args.username).first()
        if user is None:
            sys.exit(f"No account named '{args.username}'. Create it with scripts/create_admin.py.")
        user.role = args.role
        # Sessions opened under the old role end, so the new role applies now.
        db.query(UserSession).filter(UserSession.user_id == user.id).delete()
        db.commit()
        print(f"'{args.username}' is now {args.role}.")
    finally:
        db.close()

if __name__ == "__main__":
    main()
