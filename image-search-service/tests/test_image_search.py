"""Image search service tests."""

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from app import create_app
from routes import image_search as image_search_module


def make_test_image() -> bytes:
    """Create a small valid PNG image for tests."""

    image = Image.new("RGB", (10, 10), color="red")
    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")
    return image_bytes.getvalue()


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
    assert data["embedding_model"] == "CLIP-ViT-B-16+ConvNeXt-Tiny"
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


def test_upload_rejects_invalid_image(client, mocked_services):
    """Upload must reject corrupted or non-image files."""

    response = client.post(
        "/api/v1/image-search/upload",
        data={
            "image": (BytesIO(b"not-an-image"), "test.png"),
            "product_image_id": "1001",
            "product_id": "2001",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_image"


def test_upload_indexes_image(client, mocked_services):
    """Upload must embed the image and upsert it into Qdrant."""

    embedding, qdrant = mocked_services
    image_bytes = make_test_image()

    response = client.post(
        "/api/v1/image-search/upload",
        data={
            "image": (BytesIO(image_bytes), "test.png"),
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
    embedding.embed.assert_called_once_with(image_bytes)
    qdrant.client.upsert.assert_called_once()

    upsert_kwargs = qdrant.client.upsert.call_args.kwargs
    assert upsert_kwargs["wait"] is True



def test_search_rejects_invalid_top_k(client, mocked_services):
    """Search must reject top_k values outside the allowed range."""

    image_bytes = make_test_image()

    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(image_bytes), "query.png"),
            "top_k": "100",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_search_options"

@pytest.mark.parametrize("score_threshold", ["-0.01", "1.01", "abc"])
def test_search_rejects_invalid_score_threshold(
    client,
    mocked_services,
    score_threshold,
):
    """Search must reject score thresholds outside the allowed range."""

    image_bytes = make_test_image()

    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(image_bytes), "query.png"),
            "score_threshold": score_threshold,
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_search_options"


def test_search_returns_qdrant_results(client, mocked_services):
    """Search must return the results supplied by Qdrant."""

    embedding, qdrant = mocked_services
    image_bytes = make_test_image()

    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(image_bytes), "query.png"),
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
    embedding.embed.assert_called_once_with(image_bytes)
    qdrant.client.query_points.assert_called_once()
    query_kwargs = qdrant.client.query_points.call_args.kwargs
    assert query_kwargs["score_threshold"] == 0.52


def test_search_omits_threshold_when_default_disabled(
    client,
    mocked_services,
    monkeypatch,
):
    """Search should omit score_threshold when default is empty and none sent."""

    monkeypatch.setenv("DEFAULT_SCORE_THRESHOLD", "")
    _, qdrant = mocked_services
    image_bytes = make_test_image()

    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(image_bytes), "query.png"),
            "top_k": "3",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    query_kwargs = qdrant.client.query_points.call_args.kwargs
    assert "score_threshold" not in query_kwargs

@pytest.mark.parametrize("score_threshold", ["0.0", "0.5", "1.0"])
def test_search_passes_valid_score_threshold_to_qdrant(
    client,
    mocked_services,
    score_threshold,
):
    """Search must pass a valid score threshold to Qdrant."""

    _, qdrant = mocked_services
    image_bytes = make_test_image()

    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(image_bytes), "query.png"),
            "score_threshold": score_threshold,
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    query_kwargs = qdrant.client.query_points.call_args.kwargs
    assert query_kwargs["score_threshold"] == float(score_threshold)


def test_delete_existing_image_returns_deleted_true(
    client,
    mocked_services,
):
    """Delete must remove an existing vector."""

    _, qdrant = mocked_services
    qdrant.client.retrieve.return_value = [
        SimpleNamespace(id=1001)
    ]

    response = client.delete(
        "/api/v1/image-search/images/1001"
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "product_image_id": 1001,
        "deleted": True,
    }

    qdrant.client.delete.assert_called_once()
    delete_kwargs = qdrant.client.delete.call_args.kwargs
    assert delete_kwargs["wait"] is True


def test_delete_missing_image_is_idempotent(
    client,
    mocked_services,
):
    """Deleting a missing vector must remain successful."""

    _, qdrant = mocked_services
    qdrant.client.retrieve.return_value = []

    response = client.delete(
        "/api/v1/image-search/images/1001"
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "product_image_id": 1001,
        "deleted": False,
    }

    qdrant.client.delete.assert_not_called()


@pytest.mark.parametrize(
    "image_id",
    ["0", "-5", "abc", "1.5"],
)
def test_delete_rejects_invalid_ids(
    client,
    mocked_services,
    image_id,
):
    """Delete must reject invalid product image IDs."""

    response = client.delete(
        f"/api/v1/image-search/images/{image_id}"
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_ids"
    assert response.get_json()["details"] == []


def test_delete_returns_503_when_qdrant_fails(
    client,
    mocked_services,
):
    """Delete must return 503 when Qdrant fails."""

    _, qdrant = mocked_services
    qdrant.client.retrieve.side_effect = RuntimeError(
        "Qdrant unavailable"
    )

    response = client.delete(
        "/api/v1/image-search/images/1001"
    )

    assert response.status_code == 503
    assert response.get_json()["code"] == "delete_failed"
    assert response.get_json()["details"] == []


def test_health_returns_503_when_qdrant_not_ready(
    client,
    mocked_services,
):
    """Health must return 503 when Qdrant is not ready."""

    _, qdrant = mocked_services
    qdrant.is_ready.return_value = False

    response = client.get(
        "/api/v1/image-search/health"
    )

    assert response.status_code == 503
    assert response.get_json()["healthy"] is False

def test_search_rejects_missing_image(client):
    """Search must reject requests without an image."""

    response = client.post(
        "/api/v1/image-search/search",
        data={"top_k": "5"},
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "missing_image"


def test_search_rejects_invalid_image(client, mocked_services):
    """Search must reject corrupted image files."""

    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(b"not-an-image"), "query.png"),
            "top_k": "5",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_image"


def test_upload_returns_503_when_qdrant_fails(
    client,
    mocked_services,
):
    """Upload must return 503 when Qdrant fails."""

    _, qdrant = mocked_services
    qdrant.ensure_collection.side_effect = RuntimeError(
        "Qdrant unavailable"
    )

    response = client.post(
        "/api/v1/image-search/upload",
        data={
            "image": (BytesIO(make_test_image()), "test.png"),
            "product_image_id": "1001",
            "product_id": "2001",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 503
    assert response.get_json()["code"] == "upload_failed"


def test_search_returns_503_when_qdrant_fails(
    client,
    mocked_services,
):
    """Search must return 503 when Qdrant fails."""

    _, qdrant = mocked_services
    qdrant.ensure_collection.side_effect = RuntimeError(
        "Qdrant unavailable"
    )

    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(make_test_image()), "query.png"),
            "top_k": "5",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 503
    assert response.get_json()["code"] == "search_failed"


def test_health_returns_503_when_embedding_dimension_is_invalid(
    client,
    mocked_services,
):
    """Health must return 503 when embedding dimension is invalid."""

    embedding, _ = mocked_services
    embedding.dimension = 512

    response = client.get(
        "/api/v1/image-search/health"
    )

    assert response.status_code == 503

    data = response.get_json()
    assert data["healthy"] is False
    assert data["embedding_dimension"] == 512
