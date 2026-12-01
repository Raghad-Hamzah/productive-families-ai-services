"""مسارات خدمة البحث بالصورة."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from qdrant_client.http.models import PointStruct

from schemas.image_search import SearchOptions
from services.embedding_service import get_embedding_service
from services.qdrant_client import get_qdrant_service


image_search_bp = Blueprint("image_search", __name__ )


@image_search_bp.get("/api/v1/image-search/health")
def health_check():
    """فحص Flask وQdrant ونموذج Embeddings."""
    try:
        qdrant = get_qdrant_service()
        qdrant.ensure_collection()

        embedding = get_embedding_service()

        return jsonify(
            {
                "healthy": qdrant.is_ready() and embedding.dimension == 1280,
                "qdrant": qdrant.is_ready(),
                "embedding_model": "EfficientNet-B0",
                "embedding_dimension": embedding.dimension,
            }
        ), 200
    except Exception as exc:
        return jsonify(
            {
                "healthy": False,
                "reason": str(exc),
            }
        ), 503


@image_search_bp.post("/api/v1/image-search/upload")
def upload_image():
    """توليد Embedding للصورة وتخزينه في Qdrant."""
    image = request.files.get("image")
    if image is None:
        return jsonify({"code": "missing_image", "message": "image is required"}), 400

    try:
        product_image_id = int(request.form["product_image_id"])
        product_id = int(request.form["product_id"])
        if product_image_id <= 0 or product_id <= 0:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return jsonify(
            {
                "code": "invalid_ids",
                "message": "positive product_image_id and product_id are required",
            }
        ), 400

    try:
        image_bytes = image.read()
        vector = get_embedding_service().embed(image_bytes)

        qdrant = get_qdrant_service()
        qdrant.ensure_collection()
        qdrant.client.upsert(
            collection_name=qdrant.collection_name,
            points=[
                PointStruct(
                    id=product_image_id,
                    vector=vector,
                    payload={
                        "product_image_id": product_image_id,
                        "product_id": product_id,
                    },
                )
            ],
        )

        return jsonify(
            {
                "product_image_id": product_image_id,
                "product_id": product_id,
                "indexed": True,
            }
        ), 200
    except Exception as exc:
        return jsonify({"code": "upload_failed", "message": str(exc)}), 503


@image_search_bp.post("/api/v1/image-search/search")
def search_images():
    """البحث عن الصور الأقرب في Qdrant."""
    image = request.files.get("image")
    if image is None:
        return jsonify({"code": "missing_image", "message": "image is required"}), 400

    try:
        options = SearchOptions.model_validate(
            {
                "top_k": request.form.get("top_k", 5),
            }
        )
        vector = get_embedding_service().embed(image.read())

        qdrant = get_qdrant_service()
        qdrant.ensure_collection()
        response = qdrant.client.query_points(
            collection_name=qdrant.collection_name,
            query=vector,
            limit=options.top_k,
            with_payload=True,
        )

        results = [
            {
                "product_image_id": point.payload.get("product_image_id"),
                "product_id": point.payload.get("product_id"),
                "score": point.score,
            }
            for point in response.points
        ]

        return jsonify({"results": results}), 200
    except Exception as exc:
        return jsonify({"code": "search_failed", "message": str(exc)}), 503
