"""خدمة النطق العربي العصبي (Neural Arabic TTS) للمنسق الذكي."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
import logging
import os
import re
import threading

import edge_tts


logger = logging.getLogger(__name__)

DEFAULT_TTS_VOICE = "ar-SA-ZariyahNeural"
DEFAULT_TTS_RATE = "+8%"
MAX_TTS_CACHE_SIZE = 100
FALLBACK_TTS_VOICES = (
    "ar-SA-ZariyahNeural",
    "ar-SA-HamedNeural",
    "ar-EG-SalmaNeural",
    "ar-YE-MaryamNeural",
)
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
_BULLET_PREFIX_RE = re.compile(r"^\s*(?:\d+[.)-]|[-•▪◦●]+)\s*", flags=re.MULTILINE)
_CURRENCY_SAR_RE = re.compile(r"\bSAR\b", flags=re.IGNORECASE)
_CURRENCY_YER_RE = re.compile(r"\bYER\b", flags=re.IGNORECASE)
_DIGIT_WORD_BOUNDARY_RE = re.compile(r"(\d)([^\d\s.,:/\-+])")
_WORD_DIGIT_BOUNDARY_RE = re.compile(r"([^\d\s.,:/\-+])(\d)")
_MULTI_COMMA_RE = re.compile(r"(?:[،,;]+\s*){2,}")
_WHITESPACE_RE = re.compile(r"\s+")

_COMMON_WORD_DIACRITICS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<![\w\u064B-\u065F])نتاج(?![\w\u064B-\u065F])"), "نِتاج"),
    (re.compile(r"(?<![\w\u064B-\u065F])منسق(?![\w\u064B-\u065F])"), "مُنَسِّق"),
    (re.compile(r"(?<![\w\u064B-\u065F])متجر(?![\w\u064B-\u065F])"), "مَتْجَر"),
    (re.compile(r"(?<![\w\u064B-\u065F])متاجر(?![\w\u064B-\u065F])"), "مَتاجِر"),
    (re.compile(r"(?<![\w\u064B-\u065F])بخور(?![\w\u064B-\u065F])"), "بُخور"),
    (re.compile(r"(?<![\w\u064B-\u065F])فستان(?![\w\u064B-\u065F])"), "فُستان"),
    (re.compile(r"(?<![\w\u064B-\u065F])موثق(?![\w\u064B-\u065F])"), "مُوَثَّق"),
    (re.compile(r"(?<![\w\u064B-\u065F])موثقة(?![\w\u064B-\u065F])"), "مُوَثَّقَة"),
    (re.compile(r"(?<![\w\u064B-\u065F])عروض(?![\w\u064B-\u065F])"), "عُروض"),
    (re.compile(r"(?<![\w\u064B-\u065F])عطور(?![\w\u064B-\u065F])"), "عُطور"),
    (re.compile(r"(?<![\w\u064B-\u065F])باقة(?![\w\u064B-\u065F])"), "باقَة"),
    (re.compile(r"(?<![\w\u064B-\u065F])أبشري(?![\w\u064B-\u065F])"), "أَبْشِري"),
    (re.compile(r"(?<![\w\u064B-\u065F])حياك(?![\w\u064B-\u065F])"), "حَيّاك"),
    (re.compile(r"(?<![\w\u064B-\u065F])صنعاء(?![\w\u064B-\u065F])"), "صَنْعاء"),
    (re.compile(r"(?<![\w\u064B-\u065F])زفاف(?![\w\u064B-\u065F])"), "زِفاف"),
    (re.compile(r"(?<![\w\u064B-\u065F])خطوبة(?![\w\u064B-\u065F])"), "خُطوبَة"),
    (re.compile(r"(?<![\w\u064B-\u065F])عسل(?![\w\u064B-\u065F])"), "عَسَل"),
    (re.compile(r"(?<![\w\u064B-\u065F])قهوة(?![\w\u064B-\u065F])"), "قَهْوَة"),
    (re.compile(r"(?<![\w\u064B-\u065F])تنسيق(?![\w\u064B-\u065F])"), "تَنْسيق"),
    (re.compile(r"(?<![\w\u064B-\u065F])هدية(?![\w\u064B-\u065F])"), "هَدِيَّة"),
    (re.compile(r"(?<![\w\u064B-\u065F])مناسبة(?![\w\u064B-\u065F])"), "مُناسَبَة"),
    (re.compile(r"(?<![\w\u064B-\u065F])ضيافة(?![\w\u064B-\u065F])"), "ضِيافَة"),
)

_tts_cache: OrderedDict[tuple[str, str, str], bytes] = OrderedDict()
_tts_cache_lock = threading.Lock()
_tts_loop_lock = threading.Lock()
_tts_loop: asyncio.AbstractEventLoop | None = None
_tts_thread: threading.Thread | None = None
_tts_connector: object | None = None

try:
    import aiohttp as _aiohttp  # type: ignore[import-untyped]
except Exception:  # pragma: no cover
    _aiohttp = None


class TtsUnavailableError(RuntimeError):
    """يُرفع عند تعذر توليد الصوت عبر محرك النطق العربي."""


def _apply_common_diacritics(text: str) -> str:
    for pattern, replacement in _COMMON_WORD_DIACRITICS:
        text = pattern.sub(replacement, text)
    return text


def clean_text_for_speech(raw_text: str) -> str:
    """تنظيف النص وضبط علامات الوقف وفصل الأرقام وتشكيل الكلمات الشائعة لنطق عربي واضح."""
    text = str(raw_text or "")
    text = _MARKDOWN_LINK_RE.sub(r"\1", text)
    text = _EMOJI_RE.sub(" ", text)
    text = _BULLET_PREFIX_RE.sub("، ", text)
    text = _MD_SYMBOLS_RE.sub(" ", text)
    text = text.replace("\r\n", "\n").replace("\n", "، ")
    text = text.replace(";", "، ").replace("؛", "، ")
    text = text.replace("@", " ")
    text = _DIGIT_WORD_BOUNDARY_RE.sub(r"\1 \2", text)
    text = _WORD_DIGIT_BOUNDARY_RE.sub(r"\1 \2", text)
    text = _CURRENCY_SAR_RE.sub(" ريال سعودي ", text)
    text = _CURRENCY_YER_RE.sub(" ريال يمني ", text)
    text = _MULTI_COMMA_RE.sub("، ", text)
    text = _WHITESPACE_RE.sub(" ", text).strip(" ،")
    if text:
        text = _apply_common_diacritics(text)
    return text.strip()


def _ensure_tts_loop() -> asyncio.AbstractEventLoop:
    """تشغيل حلقة أحداث مستمرة لنطق أسرع عبر إعادة استخدام اتصال TLS/TCP."""
    global _tts_loop, _tts_thread
    if _tts_loop is not None and _tts_loop.is_running():
        return _tts_loop
    with _tts_loop_lock:
        if _tts_loop is not None and _tts_loop.is_running():
            return _tts_loop
        loop = asyncio.new_event_loop()
        ready = threading.Event()

        def _runner() -> None:
            asyncio.set_event_loop(loop)
            ready.set()
            loop.run_forever()

        thread = threading.Thread(target=_runner, name="coordinator-tts-loop", daemon=True)
        thread.start()
        ready.wait(timeout=2.0)
        _tts_loop = loop
        _tts_thread = thread
        return loop


def _get_active_loop_connector():
    global _tts_connector
    if _aiohttp is None:
        return None
    try:
        running = asyncio.get_running_loop()
    except RuntimeError:
        return None
    if running is not _tts_loop:
        return None
    if _tts_connector is None or getattr(_tts_connector, "closed", False):
        _tts_connector = _aiohttp.TCPConnector(limit=8, ttl_dns_cache=300)
    return _tts_connector


def _reset_tts_connector() -> None:
    global _tts_connector
    conn = _tts_connector
    _tts_connector = None
    if conn is not None and _tts_loop is not None and _tts_loop.is_running():
        try:
            asyncio.run_coroutine_threadsafe(conn.close(), _tts_loop)
        except Exception:
            pass


def _run_tts_coro(coro):
    loop = _ensure_tts_loop()
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    return future.result(timeout=20.0)


async def _synthesize_edge_tts(text: str, voice: str, *, rate: str = DEFAULT_TTS_RATE) -> bytes:
    connector = _get_active_loop_connector()
    kwargs: dict = {"text": text, "voice": voice, "rate": rate}
    if connector is not None:
        kwargs["connector"] = connector
    communicate = edge_tts.Communicate(**kwargs)
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            chunks.append(chunk["data"])
    return b"".join(chunks)


def clear_tts_cache() -> None:
    """مسح ذاكرة التخزين المؤقت للصوت (مفيد للاختبارات)."""
    with _tts_cache_lock:
        _tts_cache.clear()


def _get_cached_audio(key: tuple[str, str, str]) -> bytes | None:
    with _tts_cache_lock:
        cached = _tts_cache.get(key)
        if cached is not None:
            _tts_cache.move_to_end(key)
        return cached


def _store_cached_audio(key: tuple[str, str, str], audio_bytes: bytes) -> None:
    with _tts_cache_lock:
        _tts_cache[key] = audio_bytes
        _tts_cache.move_to_end(key)
        while len(_tts_cache) > MAX_TTS_CACHE_SIZE:
            _tts_cache.popitem(last=False)


def synthesize_arabic_speech(
    raw_text: str,
    *,
    voice: str | None = None,
    rate: str | None = None,
) -> tuple[bytes, str]:
    """توليد ملف صوتي عربي واضح (audio/mpeg) عبر edge-tts مع تخزين مؤقت LRU لآخر 100 نص."""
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

    resolved_rate = (rate or os.getenv("COORDINATOR_TTS_RATE", DEFAULT_TTS_RATE)).strip() or DEFAULT_TTS_RATE
    cache_key = (cleaned, primary_voice, resolved_rate)
    cached_audio = _get_cached_audio(cache_key)
    if cached_audio:
        return cached_audio, "audio/mpeg"

    candidates = [primary_voice, *(v for v in FALLBACK_TTS_VOICES if v != primary_voice)]
    last_exc: Exception | None = None

    for candidate_voice in candidates:
        try:
            audio_bytes = _run_tts_coro(
                _synthesize_edge_tts(cleaned, candidate_voice, rate=resolved_rate)
            )
            if audio_bytes:
                _store_cached_audio(cache_key, audio_bytes)
                return audio_bytes, "audio/mpeg"
        except Exception as exc:
            last_exc = exc
            _reset_tts_connector()
            logger.warning(
                "TTS synthesis attempt failed; voice=%s error_type=%s",
                candidate_voice,
                type(exc).__name__,
            )

    if last_exc is not None:
        raise TtsUnavailableError("tts_synthesis_failed") from last_exc
    raise TtsUnavailableError("tts_empty_audio")
