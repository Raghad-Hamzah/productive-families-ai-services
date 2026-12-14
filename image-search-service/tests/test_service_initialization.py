from concurrent.futures import ThreadPoolExecutor
import threading
import time

import pytest

from services import embedding_service, qdrant_client


@pytest.mark.parametrize(
    ("service_module", "singleton_name", "class_name", "getter_name"),
    [
        (
            embedding_service,
            "_embedding_service",
            "EmbeddingService",
            "get_embedding_service",
        ),
        (
            qdrant_client,
            "_qdrant_service",
            "QdrantService",
            "get_qdrant_service",
        ),
    ],
)
def test_service_is_initialized_only_once_under_concurrency(
    monkeypatch,
    service_module,
    singleton_name,
    class_name,
    getter_name,
):
    monkeypatch.setattr(service_module, singleton_name, None)

    creation_count = 0
    count_lock = threading.Lock()
    start_together = threading.Barrier(12)

    def create_fake_service():
        nonlocal creation_count
        with count_lock:
            creation_count += 1
        time.sleep(0.05)
        return object()

    monkeypatch.setattr(service_module, class_name, create_fake_service)
    getter = getattr(service_module, getter_name)

    def call_getter(_):
        start_together.wait(timeout=10)
        return getter()

    with ThreadPoolExecutor(max_workers=12) as executor:
        instances = list(executor.map(call_getter, range(12)))

    assert creation_count == 1
    assert all(instance is instances[0] for instance in instances)
