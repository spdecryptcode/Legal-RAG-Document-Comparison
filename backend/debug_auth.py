#!/usr/bin/env python3
"""Debug script to check database connection and user data."""
import asyncio
from sqlalchemy import select, text
from app.db.session import async_session_factory, engine
from app.config import settings

async def check():
    print(f"DB URL: {settings.database_url}")
    print(f"Debug: {settings.debug}")
    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT current_database(), inet_server_port()"))
        row = result.fetchone()
        print(f"Connected to DB: {row[0]} on port: {row[1]}")

    from app.services.auth import authenticate_user
    async with async_session_factory() as session:
        try:
            user = await authenticate_user(session, "admin@example.com", "admin123")
            print(f"Auth SUCCESS: {user.email}")
        except Exception as e:
            print(f"Auth FAILED: {e}")

    await engine.dispose()

asyncio.run(check())
