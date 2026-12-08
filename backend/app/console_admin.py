"""python -m app.console_admin create --email ops@soon.ci : creates a Soon platform admin (password typed twice)."""
import argparse
import asyncio
import getpass
import sys

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import db
from app.models import PlatformAdmin
from app.security import hash_password


async def create_admin(session: AsyncSession, email: str, password: str) -> PlatformAdmin:
    if len(password) < 12:
        raise ValueError("Le mot de passe doit contenir au moins 12 caractères")
    admin = PlatformAdmin(email=email.strip().lower(), password_hash=hash_password(password))
    session.add(admin)
    try:
        await session.flush()
    except IntegrityError:
        raise ValueError("Un administrateur utilise déjà cet email")
    return admin


async def _create(email: str, password: str) -> None:
    async for s in db.console_session():
        await create_admin(s, email, password)
    await db.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.console_admin")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("create").add_argument("--email", required=True)
    args = parser.parse_args()
    password = getpass.getpass("Mot de passe : ")
    if password != getpass.getpass("Confirmez le mot de passe : "):
        sys.exit("Les mots de passe ne correspondent pas")
    try:
        asyncio.run(_create(args.email, password))
    except ValueError as e:
        sys.exit(str(e))
    print(f"Administrateur créé : {args.email.strip().lower()}")


if __name__ == "__main__":
    main()
