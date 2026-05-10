from __future__ import annotations

import asyncio
import io
import logging

import aiohttp
import imagehash
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

ALLOWED_CONTENT_TYPES = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/jpg",
        "image/webp",
        "image/gif",
    }
)
MAX_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_DIMENSION = 4096
DOWNLOAD_TIMEOUT = aiohttp.ClientTimeout(total=10)


async def download_image_bytes(url: str, *, content_type: str | None = None) -> bytes | None:
    """Sandboxed image download. Returns None on any failure or oversize."""
    if content_type is not None and content_type not in ALLOWED_CONTENT_TYPES:
        return None
    try:
        async with (
            aiohttp.ClientSession(timeout=DOWNLOAD_TIMEOUT) as session,
            session.get(url) as resp,
        ):
            if resp.status != 200:
                return None
            content_length = resp.content_length
            if content_length and content_length > MAX_BYTES:
                return None
            buf = await resp.read()
            if len(buf) > MAX_BYTES:
                return None
            return buf
    except (TimeoutError, aiohttp.ClientError, OSError) as exc:
        logger.debug("Image download failed for %s: %s", url, exc)
        return None


def _compute_phash_sync(buf: bytes) -> str | None:
    try:
        with Image.open(io.BytesIO(buf)) as img:
            if img.width > MAX_DIMENSION or img.height > MAX_DIMENSION:
                return None
            img.load()
            return str(imagehash.phash(img))
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.debug("phash compute failed: %s", exc)
        return None


async def compute_phash(buf: bytes) -> str | None:
    return await asyncio.to_thread(_compute_phash_sync, buf)


def hamming_distance(a: str, b: str) -> int:
    """Hamming distance between two hex-encoded pHash strings.

    Returns -1 if the strings have mismatched lengths (incompatible hashes).
    """
    if len(a) != len(b):
        return -1
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def is_match(a: str, b: str, threshold: int) -> bool:
    d = hamming_distance(a, b)
    return d != -1 and d <= threshold
