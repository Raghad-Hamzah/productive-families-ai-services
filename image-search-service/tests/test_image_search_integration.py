"""Integration tests for Image Search with real Qdrant."""

from __future__ import annotations

import os
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image

if os.getenv("RUN_INTEGRATION_TESTS") != "1":
    pytest.skip(
        "Integration tests require RUN_INTEGRATION_TESTS=1",
        allow_module_level=True,
    )

from app import create_app


@pytest.fixture()
def client():
    """Create a Flask client for integration tests."""
    app = create_app()
    app.config.update(TESTING=True)

    with app.test_client() as test_client:
        yield test_client


@pytest.fixture()
def test_product_image_id():
    """Generate a unique positive Qdrant point ID."""
    return int(uuid4().int % 1_000_000_000) + 1_000_000_000


@pytest.fixture()
def valid_image_bytes():
    """Create a valid JPEG image in memory."""
    image = Image.new("RGB", (64, 64), color=(220, 80, 80))
    output = BytesIO()
    image.save(output, format="JPEG")
    return output.getvalue()


def test_real_qdrant_upload_search_upsert_and_delete(
    client,
    test_product_image_id,
    valid_image_bytes,
):
    """Test the complete image lifecycle against real Qdrant."""
    upload_data = {
        "image": (BytesIO(valid_image_bytes), "product.jpg"),
        "product_image_id": str(test_product_image_id),
        "product_id": "990001",
    }

    upload_response = client.post(
        "/api/v1/image-search/upload",
        data=upload_data,
        content_type="multipart/form-data",
    )

    assert upload_response.status_code == 200
    assert upload_response.get_json() == {
        "product_image_id": test_product_image_id,
        "product_id": 990001,
        "indexed": True,
    }

    # Re-uploading the same ID must replace the existing vector.
    upsert_response = client.post(
        "/api/v1/image-search/upload",
        data={
            "image": (BytesIO(valid_image_bytes), "product-replaced.jpg"),
            "product_image_id": str(test_product_image_id),
            "product_id": "990002",
        },
        content_type="multipart/form-data",
    )

    assert upsert_response.status_code == 200
    assert upsert_response.get_json()["product_image_id"] == (
        test_product_image_id
    )

    search_response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(valid_image_bytes), "query.jpg"),
            "top_k": "5",
        },
        content_type="multipart/form-data",
    )

    assert search_response.status_code == 200

    results = search_response.get_json()["results"]
    matching_results = [
        result
        for result in results
        if result["product_image_id"] == test_product_image_id
    ]

    assert matching_results
    assert matching_results[0]["product_id"] == 990002

    delete_response = client.delete(
        f"/api/v1/image-search/images/{test_product_image_id}"
    )

    assert delete_response.status_code == 200
    assert delete_response.get_json() == {
        "product_image_id": test_product_image_id,
        "deleted": True,
    }

    post_delete_search = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(valid_image_bytes), "query-after-delete.jpg"),
            "top_k": "5",
        },
        content_type="multipart/form-data",
    )

    assert post_delete_search.status_code == 200
    post_delete_results = post_delete_search.get_json()["results"]
    assert all(
        result["product_image_id"] != test_product_image_id
        for result in post_delete_results
    )

    repeated_delete_response = client.delete(
        f"/api/v1/image-search/images/{test_product_image_id}"
    )

    assert repeated_delete_response.status_code == 200
    assert repeated_delete_response.get_json() == {
        "product_image_id": test_product_image_id,
        "deleted": False,
    }

def test_real_qdrant_search_with_threshold_and_multiple_product_images(
    client,
    test_product_image_id,
    valid_image_bytes,
):
    """Search should return multiple indexed images belonging to one product."""

    second_image_id = int(uuid4().int % 1_000_000_000) + 1_000_000_000
    product_id = 990003
    image_ids = [test_product_image_id, second_image_id]

    try:
        for image_id in image_ids:
            upload_response = client.post(
                "/api/v1/image-search/upload",
                data={
                    "image": (BytesIO(valid_image_bytes), "product.jpg"),
                    "product_image_id": str(image_id),
                    "product_id": str(product_id),
                },
                content_type="multipart/form-data",
            )
            assert upload_response.status_code == 200

        search_response = client.post(
            "/api/v1/image-search/search",
            data={
                "image": (BytesIO(valid_image_bytes), "query.jpg"),
                "top_k": "20",
                "score_threshold": "0.5",
            },
            content_type="multipart/form-data",
        )

        assert search_response.status_code == 200
        results = search_response.get_json()["results"]
        matching_results = [
            result for result in results if result["product_id"] == product_id
        ]

        assert {result["product_image_id"] for result in matching_results} == set(
            image_ids
        )
        assert all(result["score"] >= 0.5 for result in matching_results)

        dedup_response = client.post(
            "/api/v1/image-search/search",
            data={
                "image": (BytesIO(valid_image_bytes), "query.jpg"),
                "top_k": "20",
                "score_threshold": "0.5",
                "deduplicate_products": "true",
            },
            content_type="multipart/form-data",
        )
        assert dedup_response.status_code == 200
        dedup_results = dedup_response.get_json()["results"]
        dedup_product_matches = [
            result for result in dedup_results if result["product_id"] == product_id
        ]
        assert len(dedup_product_matches) == 1
        assert dedup_product_matches[0]["product_image_id"] in set(image_ids)
    finally:
        for image_id in image_ids:
            client.delete(f"/api/v1/image-search/images/{image_id}")


@pytest.mark.parametrize("top_k", ["0", "21", "abc"])
def test_real_service_rejects_invalid_top_k(client, valid_image_bytes, top_k):
    """Search must reject invalid top_k values."""
    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(valid_image_bytes), "query.jpg"),
            "top_k": top_k,
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_search_options"


def test_real_service_rejects_invalid_image(client):
    """Search must reject corrupted image data."""
    response = client.post(
        "/api/v1/image-search/search",
        data={
            "image": (BytesIO(b"not-a-real-image"), "broken.jpg"),
            "top_k": "5",
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 400
    assert response.get_json()["code"] == "invalid_image"
