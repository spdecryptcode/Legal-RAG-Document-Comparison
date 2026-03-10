"""FastAPI dependency injection for auth, DB sessions, rate limiting."""

from collections.abc import AsyncGenerator

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.redis import redis_client
from app.config import settings
from app.db.session import get_session
from app.models.user import User
from app.services.auth import get_current_user
from app.utils.exceptions import AuthenticationError

security = HTTPBearer(auto_error=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session."""
    async for session in get_session():
        yield session


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    session: AsyncSession = Depends(get_db),
) -> User | None:
    """Get the current user if a valid token is provided, else None."""
    if not credentials:
        return None
    try:
        return await get_current_user(session, credentials.credentials)
    except Exception:
        return None


async def get_required_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    session: AsyncSession = Depends(get_db),
) -> User:
    """Get the current user; raises 401 if not authenticated."""
    if not credentials:
        raise AuthenticationError("Authentication required")
    return await get_current_user(session, credentials.credentials)


async def rate_limit(
    request: Request,
    x_forwarded_for: str | None = Header(None),
) -> None:
    """Rate limiting dependency using Redis sliding window."""
    if not settings.rate_limit_enabled:
        return

    # Use forwarded IP or client IP
    client_ip = x_forwarded_for or request.client.host if request.client else "unknown"
    key = f"rate_limit:{client_ip}:{request.url.path}"

    try:
        allowed, remaining = await redis_client.check_rate_limit(
            key=key,
            max_requests=settings.rate_limit_requests,
            window_seconds=settings.rate_limit_window_seconds,
        )
    except Exception:
        # Redis unavailable — skip rate limiting
        return

    if not allowed:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Try again later.",
            headers={"Retry-After": str(settings.rate_limit_window_seconds)},
        )
