"""خدمة النطق العربي العصبي (Neural Arabic TTS) للمنسق الذكي."""

from __future__ import annotations

import asyncio
import logging
import os
import re

import edge_tts


logger = logging.getLogger(__name__)

DEFAULT_TTS_VOICE = "ar-SA-ZariyahNeural"
FALLBACK_TTS_VOICES = ("ar-SA-ZariyahNeural", "ar-SA-HamedNeural", "ar-YE-MaryamNeural")
ALLOWED_ARABIC_VOICES = frozenset(
    {
        "ar-SA-ZariyahNeural",
        "ar-SA-HamedNeural",
        "ar-YE-MaryamNeural",
        "ar-YE-SalehNeural",
        "ar-AE-FatimaNeural",
        "ar-EG-SalmaNeural",
    }
)

_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_EMOJI_RE = re.compile(
    r"[\U00010000-\U0010FFFF\u2600-\u27BF\u2300-\u23FF\u2B50\uFE0F\u200D]+"
)
_MD_SYMBOLS_RE = re.compile(r"[`*_~#>|\\]+")
_BULLET_PREFIX_RE = re.compile(r"^\s*[-•▪◦●]+\s*", flags=re.MULTILINE)
_CURRENCY_SAR_RE = re.compile(r"\bSAR\b", flags=re.IGNORECASE)
_CURRENCY_YER_RE = re.compile(r"\bYER\b", flags=re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")


class TtsUnavailableError(RuntimeError):
    """يُرفع عند تعذر توليد الصوت عبر محرك النطق العربي."""


def clean_text_for_speech(raw_text: str) -> str:
    """تنظيف النص من الرموز والإيموجي وعلامات Markdown ليكون النطق العربي طبيعيًا وواضحًا."""
    text = str(raw_text or "")
    text = _MARKDOWN_LINK_RE.sub(r"\1", text)
    text = _EMOJI_RE.sub(" ", text)
    text = _BULLET_PREFIX_RE.sub("، ", text)
    text = _MD_SYMBOLS_RE.sub(" ", text)
    text = _CURRENCY_SAR_RE.sub("ريال سعودي", text)
    text = _CURRENCY_YER_RE.sub("ريال يمني", text)
    text = text.replace("@", " ")
    text = text.replace("\n", "، ")
    text = _WHITESPACE_RE.sub(" ", text).strip(" ،")
    return text.strip()


async def _synthesize_edge_tts(text: str, voice: str) -> bytes:
    communicate = edge_tts.Communicate(text=text, voice=voice)
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            chunks.append(chunk["data"])
    return b"".join(chunks)


def synthesize_arabic_speech(
    raw_text: str,
    *,
    voice: str | None = None,
) -> tuple[bytes, str]:
    """توليد ملف صوتي عربي واضح (audio/mpeg) عبر محرك edge-tts العصبي."""
    cleaned = clean_text_for_speech(raw_text)
    if not cleaned:
        raise ValueError("empty_speech_text")

    env_voice = os.getenv("COORDINATOR_TTS_VOICE", DEFAULT_TTS_VOICE).strip() or DEFAULT_TTS_VOICE
    requested_voice = (voice or "").strip()
    if requested_voice and requested_voice in ALLOWED_ARABIC_VOICES:
        primary_voice = requested_voice
    elif env_voice in ALLOWED_ARABIC_VOICES:
        primary_voice = env_voice
    else:
        primary_voice = DEFAULT_TTS_VOICE

    candidates = [primary_voice, *(v for v in FALLBACK_TTS_VOICES if v != primary_voice)]
    last_exc: Exception | None = None

    for candidate_voice in candidates:
        try:
            audio_bytes = asyncio.run(_synthesize_edge_tts(cleaned, candidate_voice))
            if audio_bytes:
                return audio_bytes, "audio/mpeg"
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "TTS synthesis attempt failed; voice=%s error_type=%s",
                candidate_voice,
                type(exc).__name__,
            )

    if last_exc is not None:
        raise TtsUnavailableError("tts_synthesis_failed") from last_exc
    raise TtsUnavailableError("tts_empty_audio")
