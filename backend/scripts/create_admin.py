#!/usr/bin/env python3
"""Create an admin user for the Legal RAG system.

Usage:
    python -m scripts.create_admin --email admin@example.com --password SecurePass123!
    # Or via Makefile:
    make create-admin EMAIL=admin@example.com PASSWORD=SecurePass123!
"""

import argparse
import asyncio
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db.session import async_session_factory, engine
from app.models.user import User
from app.services.auth import hash_password


async def create_admin(email: str, password: str, full_name: str = "Admin") -> None:
    """Create an admin user in the database."""
    async with async_session_factory() as session:
        from sqlalchemy import select

        # Check if user already exists
        result = await session.execute(select(User).where(User.email == email))
        existing = result.scalar_one_or_none()

        if existing:
            print(f"User with email '{email}' already exists (id: {existing.id})")
            if not existing.is_admin:
                existing.is_admin = True
                session.add(existing)
                await session.commit()
                print("Updated to admin")
            return

        # Create user
        user = User(
            email=email,
            hashed_password=hash_password(password),
            full_name=full_name,
            is_admin=True,
            is_active=True,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)

        print("Admin user created successfully!")
        print(f"  ID:    {user.id}")
        print(f"  Email: {user.email}")
        print(f"  Name:  {user.full_name}")
        print(f"  Admin: {user.is_admin}")

    await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Create admin user")
    parser.add_argument("--email", required=True, help="Admin email address")
    parser.add_argument("--password", required=True, help="Admin password")
    parser.add_argument("--name", default="Admin", help="Full name (default: Admin)")

    args = parser.parse_args()

    if len(args.password) < 8:
        print("Error: Password must be at least 8 characters")
        sys.exit(1)

    asyncio.run(create_admin(args.email, args.password, args.name))


if __name__ == "__main__":
    main()
