"""
Content hashing utilities for deduplication and embedding caching.
"""

from __future__ import annotations

import hashlib

from app.utils.text import normalize_text


def content_hash(text: str | bytes) -> str:
    """
    Generate SHA-256 hash of content for contract deduplication.
    Accepts both raw bytes (file content) and strings (extracted text).
    """
    if isinstance(text, bytes):
        return hashlib.sha256(text).hexdigest()
    normalized = normalize_text(text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def embedding_cache_key(text: str, instruction: str = "") -> str:
    """
    Generate cache key for embedding dedup.
    Same text + instruction = same embedding, no need to regenerate.
    """
    payload = f"{instruction}{normalize_text(text)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
