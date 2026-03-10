"""API v1 router — aggregates all endpoint modules."""

from fastapi import APIRouter

from app.api.v1 import auth, contracts, health, jobs, analysis, search, redline, export

api_router = APIRouter()

api_router.include_router(health.router, tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(contracts.router, prefix="/contracts", tags=["Contracts"])
api_router.include_router(search.router, prefix="/search", tags=["Search"])
api_router.include_router(analysis.router, prefix="/analysis", tags=["Analysis"])
api_router.include_router(redline.router, prefix="/redline", tags=["Redlining"])
api_router.include_router(export.router, prefix="/export", tags=["Export"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["Jobs"])
