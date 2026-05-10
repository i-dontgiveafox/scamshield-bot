from __future__ import annotations

import asyncio
import io
import logging
from threading import Lock
from typing import Any

logger = logging.getLogger(__name__)

_reader: Any = None
_reader_lock = Lock()


def _get_reader() -> Any:
    """Lazy-load easyocr Reader the first time it's needed.

    The first call downloads the model (~50MB) to ~/.EasyOCR/ — keep this
    out of bot startup so the bot can come online before the model is ready.
    """
    global _reader
    with _reader_lock:
        if _reader is None:
            import easyocr

            logger.info("Loading easyocr reader (English) — first run downloads model")
            _reader = easyocr.Reader(["en"], gpu=False, verbose=False)
        return _reader


def _read_text_sync(image_bytes: bytes) -> list[str]:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(image_bytes)) as img:
            img.load()
            arr = img.convert("RGB")
        import numpy as np

        result = _get_reader().readtext(np.array(arr), detail=0)
        return [str(t).strip() for t in result if str(t).strip()]
    except Exception as exc:
        logger.warning("OCR failed: %s", exc)
        return []


async def extract_text(image_bytes: bytes) -> list[str]:
    return await asyncio.to_thread(_read_text_sync, image_bytes)
