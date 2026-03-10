"""Authentication endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_required_user
from app.models.user import User
from app.schemas.auth import (
    TokenPair,
    TokenRefresh,
    UserCreate,
    UserLogin,
    UserResponse,
)
from app.services.auth import (
    authenticate_user,
    create_token_pair,
    decode_token,
    register_user,
)
from app.utils.exceptions import AuthenticationError

router = APIRouter()


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(data: UserCreate, session: AsyncSession = Depends(get_db)):
    """Register a new user account."""
    return await register_user(session, data)


@router.post("/login", response_model=TokenPair)
async def login(data: UserLogin, session: AsyncSession = Depends(get_db)):
    """Authenticate and receive JWT tokens."""
    user = await authenticate_user(session, data.email, data.password)
    return create_token_pair(user.id, user.email)


@router.post("/refresh", response_model=TokenPair)
async def refresh(data: TokenRefresh, session: AsyncSession = Depends(get_db)):
    """Refresh an access token using a refresh token."""
    payload = decode_token(data.refresh_token)
    if payload.get("type") != "refresh":
        raise AuthenticationError("Invalid refresh token")

    user_id = payload.get("sub")
    if not user_id:
        raise AuthenticationError("Invalid token payload")

    from sqlalchemy import select

    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise AuthenticationError("User not found or deactivated")

    return create_token_pair(user.id, user.email)


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_required_user)):
    """Get the current authenticated user."""
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        created_at=user.created_at.isoformat(),
    )
