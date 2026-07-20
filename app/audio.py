from __future__ import annotations

import hashlib
import logging
from pathlib import Path
import httpx

from app.settings import get_settings

logger = logging.getLogger(__name__)


def _get_text_hash(text: str) -> str:
    # Normalize text to avoid redundant cache misses on spacing/casing differences
    normalized = " ".join(text.strip().lower().split())
    return hashlib.md5(normalized.encode("utf-8")).hexdigest()


def get_audio_url_for_text(text: str) -> str | None:
    """Synthesizes text using ElevenLabs or retrieves from cache.

    Returns the relative public URL (e.g. /audio/hash.mp3) or None if ElevenLabs is not set up/fails.
    """
    settings = get_settings()
    if not settings.elevenlabs_api_key:
        return None

    # Ensure cache dir exists
    cache_dir = settings.audio_cache_dir
    cache_dir.mkdir(parents=True, exist_ok=True)

    text_hash = _get_text_hash(text)
    filename = f"{text_hash}.mp3"
    file_path = cache_dir / filename

    # Check if cached
    if file_path.exists():
        logger.info("Serving audio for text from cache: %s", text[:30])
        return f"/audio/{filename}"

    # Generate audio from ElevenLabs
    try:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{settings.elevenlabs_voice_id}"
        headers = {
            "xi-api-key": settings.elevenlabs_api_key,
            "Content-Type": "application/json",
        }
        # Use eleven_monolingual_v1 or eleven_multilingual_v1 (which supports en-IN accent very well)
        data = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
            },
        }

        logger.info("Requesting ElevenLabs TTS for text: %s", text[:30])
        response = httpx.post(url, headers=headers, json=data, timeout=15.0)
        
        if response.status_code != 200:
            logger.error("ElevenLabs error %d: %s", response.status_code, response.text)
            return None

        # Write to cache
        file_path.write_bytes(response.content)
        return f"/audio/{filename}"

    except Exception as e:
        logger.exception("Failed to synthesize text via ElevenLabs: %s", e)
        return None
