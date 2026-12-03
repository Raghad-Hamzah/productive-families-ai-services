"""Image search service tests."""

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app import create_app
from routes import image_search as image_search_module


@pytest.fixture()
def client():
    """Create a Flask test client."""
    app = create_app()
    app.config.update(TESTING=True)

    with app.test_client() as test_client:
        yield test_client


@pytest.fixture()
def mocked_services(monkeypatch):
    """Replace Embedding and Qdrant services with test doubles."""
    embedding = Mock()
    embedding.dimension = 1280
    embedding.embed.return_value = [0.1, 0.2, 0.3]

    qdrant = Mock()
    qdrant.collection_name = "product_images"
    qdrant.is_ready.return_value = True
    qdrant.client.query_points.return_value = SimpleNamespace(
        points=[
            SimpleNamespace(
                payload={
                    "product_image_id": 1001,
                    "product_id": 2001,
                },
                score=0.99,
            )
        ]
    )

    monkeypatch.setattr(
        image_search_module,
        "get_embedding_service",
        lambda: embedding,
    )
    monkeypatch.setattr(
        image_search_module,
        "get_qdrant_service",
        lambda: qdrant,
    )

    return embedding, qdrant


def test_health_returns_healthy(client, mocked_services):
    """Health endpoint must report healthy dependencies."""
    response = client.get("/api/v1/image-search/health")

    assert response.status_code == 200

    data = response.get_json()

    assert data["healthy"] is True
    assert data["qdrant"] is True
    assert data["embedding_model"] == "EfficientNet-B0"
    assert data["embedding_dimension"] == 1280


def test_upload_rejects_missing_image(client):
    """Upload must reject requests without an image."""
    response = client.post(
        "/api/v1/image-search/upload",
        data={
            "product_image_id": "1001",
            "product_id": "2001",
        },
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "missing_image"


def test_upload_rejects_invalid_ids(client, mocked_services):
    """Upload must reject non-positive IDs."""
    response = client.post(
        "/api/v1/image-search/upload",
        data={
            "image": (BytesIO(b"fake-image"), "test.png"),
            "product_image_id": "0",
            "product_id": "2001",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_ids"


def test_upload_indexes_image(client, mocked_services):
    """Upload must embed the image and upsert it into Qdrant."""
    embedding, qdrant = mocked_services

    response = client.post(
        "/api/v1/image-search/upload",
        data={
            "image": (BytesIO(b"fake-image"), "test.png"),
            "product_image_id": "1001",
            "product_id": "2001",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data == {
        "product_image_id": 1001,
        "product_id": 2001,
        "indexed": True,
    }
    embedding.embed.assert_called_once_with(b"fake-image")
    qdrant.client.upsert.assert_called_once()


def test_search_returns_qdrant_results(client, mocked_services):
    """Search must return the results supplied by Qdrant."""
    embedding, qdrant = mocked_services

    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(b"query-image"), "query.png"),
            "top_k": "3",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200

    data = response.get_json()

    assert data["results"] == [
        {
            "product_image_id": 1001,
            "product_id": 2001,
            "score": 0.99,
        }
    ]
    embedding.embed.assert_called_once_with(b"query-image")
    qdrant.client.query_points.assert_called_once()
