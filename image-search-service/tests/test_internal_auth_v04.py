from io import BytesIO
from unittest.mock import Mock

import pytest
from PIL import Image

from app import create_app
from routes import image_search as image_search_module


@pytest.fixture()
def client(monkeypatch):
    embedding = Mock()
    embedding.dimension = 1280
    qdrant = Mock()
    qdrant.is_ready.return_value = True
    monkeypatch.setattr(image_search_module, "get_embedding_service", lambda: embedding)
    monkeypatch.setattr(image_search_module, "get_qdrant_service", lambda: qdrant)
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as test_client:
        yield test_client


def make_image():
    image = Image.new("RGB", (8, 8), color="red")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_internal_token_is_optional_when_unset(client, monkeypatch):
    monkeypatch.delenv("AI_INTERNAL_TOKEN", raising=False)
    response = client.post("/api/v1/image-search/search")
    assert response.status_code == 400
    assert response.get_json()["code"] == "missing_image"


def test_internal_token_rejects_missing_or_wrong_key(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "expected-secret")
    for headers in ({}, {"X-Internal-Service-Key": "wrong-secret"}):
        response = client.post("/api/v1/image-search/search", headers=headers)
        assert response.status_code == 401
        assert response.get_json()["code"] == "unauthorized"


def test_internal_token_accepts_matching_key(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "expected-secret")
    response = client.post(
        "/api/v1/image-search/search",
        headers={"X-Internal-Service-Key": "expected-secret"},
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == "missing_image"


def test_health_does_not_require_internal_token(client, monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_TOKEN", "expected-secret")
    response = client.get("/api/v1/image-search/health")
    assert response.status_code == 200


def test_503_errors_do_not_disclose_qdrant_details(client, monkeypatch):
    monkeypatch.delenv("AI_INTERNAL_TOKEN", raising=False)
    qdrant = Mock()
    qdrant.ensure_collection.side_effect = RuntimeError("private-qdrant-detail")
    monkeypatch.setattr(image_search_module, "get_qdrant_service", lambda: qdrant)

    health = client.get("/api/v1/image-search/health")
    assert health.status_code == 503
    assert health.get_json()["reason"] == "service_unavailable"
    assert "private-qdrant-detail" not in health.get_data(as_text=True)

    image_bytes = make_image()
    requests = [
        client.post(
            "/api/v1/image-search/upload",
            data={
                "image": (BytesIO(image_bytes), "test.png"),
                "product_image_id": "10",
                "product_id": "20",
            },
            content_type="multipart/form-data",
        ),
        client.post(
            "/api/v1/image-search/search",
            data={"image": (BytesIO(image_bytes), "query.png")},
            content_type="multipart/form-data",
        ),
        client.delete("/api/v1/image-search/images/10"),
    ]
    for response in requests:
        assert response.status_code == 503
        assert "private-qdrant-detail" not in response.get_data(as_text=True)
