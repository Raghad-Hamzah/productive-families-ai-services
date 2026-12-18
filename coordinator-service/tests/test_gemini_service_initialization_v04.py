"""Concurrency test for the singleton Gemini service initialization."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from services import gemini_service as gemini_module


def test_get_gemini_service_initializes_once_under_concurrency(monkeypatch):
    created = []
    created_lock = threading.Lock()
    start = threading.Barrier(12)

    class FakeGeminiService:
        def __init__(self):
            time.sleep(0.02)
            with created_lock:
                created.append(self)

    monkeypatch.setattr(gemini_module, "_gemini_service", None)
    monkeypatch.setattr(gemini_module, "GeminiService", FakeGeminiService)

    def get_after_barrier():
        start.wait(timeout=5)
        return gemini_module.get_gemini_service()

    with ThreadPoolExecutor(max_workers=12) as executor:
        services = list(executor.map(lambda _: get_after_barrier(), range(12)))

    assert len(created) == 1
    assert len({id(service) for service in services}) == 1
