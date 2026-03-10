#!/usr/bin/env python3
"""Seed the database with sample data for development.

Creates sample users and contracts for testing.
Does NOT upload actual files — only creates DB records.

Usage:
    python -m scripts.seed_data
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.db.session import async_session_factory, engine
from app.models.contract import Contract
from app.models.user import User
from app.services.auth import hash_password


SAMPLE_USERS = [
    {
        "email": "admin@legalrag.dev",
        "password": "admin123!",
        "full_name": "Dev Admin",
        "role": "admin",
    },
    {
        "email": "reviewer@legalrag.dev",
        "password": "reviewer123!",
        "full_name": "Jane Reviewer",
        "role": "user",
    },
    {
        "email": "analyst@legalrag.dev",
        "password": "analyst123!",
        "full_name": "John Analyst",
        "role": "user",
    },
]


async def seed():
    """Seed database with sample data."""
    async with async_session_factory() as session:
        from sqlalchemy import select, func

        # Check if data already exists
        user_count = await session.execute(select(func.count(User.id)))
        if (user_count.scalar() or 0) > 0:
            print("Database already has data. Skipping seed.")
            print("To re-seed, truncate the tables first.")
            return

        # Create users
        print("Creating sample users...")
        for user_data in SAMPLE_USERS:
            user = User(
                email=user_data["email"],
                hashed_password=hash_password(user_data["password"]),
                full_name=user_data["full_name"],
                role=user_data["role"],
                is_active=True,
            )
            session.add(user)
            print(f"  Created: {user_data['email']} ({user_data['role']})")

        await session.commit()

        print(f"\nSeeded {len(SAMPLE_USERS)} users.")
        print("\nLogin credentials:")
        for u in SAMPLE_USERS:
            print(f"  {u['email']} / {u['password']}")

    await engine.dispose()


def main():
    asyncio.run(seed())


if __name__ == "__main__":
    main()
