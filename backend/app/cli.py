"""Administrator commands.

python -m app.cli create-account --role staff --name "Office" --email office@example.com
python -m app.cli add-category --name "10 Marla" --fee 5000
"""

import argparse
import getpass
import sys
from decimal import Decimal

from pydantic import BaseModel, EmailStr, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import get_engine
from app.models import HouseCategory, User
from app.schemas.auth import Name, NewPassword


class NewAccount(BaseModel):
    full_name: Name
    email: EmailStr
    password: NewPassword


def create_account(db: Session, role: str, full_name: str, email: str, password: str) -> User:
    """Creates a staff or gate guard account; residents join by invitation only."""
    if role not in ("staff", "guard"):
        raise ValueError("only staff and guard accounts are created here")
    data = NewAccount(full_name=full_name, email=email, password=password)
    if db.scalar(select(User.id).where(User.email == data.email.lower())):
        raise ValueError("this email address already has an account")
    user = User(
        full_name=data.full_name, email=data.email.lower(), role=role, password_hash=hash_password(data.password)
    )
    db.add(user)
    db.flush()
    return user


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    account = commands.add_parser("create-account")
    account.add_argument("--role", choices=("staff", "guard"), required=True)
    account.add_argument("--name", required=True)
    account.add_argument("--email", required=True)
    category = commands.add_parser("add-category")
    category.add_argument("--name", required=True)
    category.add_argument("--fee", type=Decimal, required=True)
    args = parser.parse_args()

    with Session(get_engine()) as db:
        if args.command == "create-account":
            password = getpass.getpass("Password: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
            try:
                create_account(db, args.role, args.name, args.email, password)
            except ValidationError as err:
                sys.exit("\n".join(f"{e['loc'][0]}: {e['msg']}" for e in err.errors()))
            except ValueError as err:
                sys.exit(str(err))
        else:
            db.add(HouseCategory(name=args.name, monthly_fee=args.fee))
        db.commit()
    print("done")


if __name__ == "__main__":
    main()
