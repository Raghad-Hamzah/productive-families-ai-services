"""مسارات خدمة البحث بالصورة."""

from __future__ import annotations

import logging
from io import BytesIO
import re

from flask import Blueprint, jsonify, request
from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError
from qdrant_client.http import models
from qdrant_client.http.models import PointStruct

from config import EMBEDDING_MODEL_NAME, get_default_score_threshold
from schemas.image_search import SearchOptions
from services.embedding_service import get_embedding_service
from services.qdrant_client import get_qdrant_service


image_search_bp = Blueprint("image_search", __name__ )

MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024
logger = logging.getLogger(__name__)


def _validate_image(image_bytes: bytes) -> None:
    """التحقق من أن البيانات صورة صالحة غير تالفة ولم تتجاوز الحجم المسموح."""

    if not image_bytes:
        raise ValueError("image file is empty")

    if len(image_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise ValueError("image file is too large; maximum size is 10 MB")

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image.verify()
        with Image.open(BytesIO(image_bytes)) as decoded:
            decoded.load()
            width, height = decoded.size
            if width <= 0 or height <= 0:
                raise ValueError("invalid image dimensions")
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise ValueError("invalid image file") from exc


def _deduplicate_results_by_product(raw_results: list[dict], limit: int) -> list[dict]:
    """تجميع نتائج البحث حسب product_id مع الاحتفاظ بأعلى درجة تشابه لكل منتج."""
    best_by_product: dict[int, dict] = {}
    for item in raw_results:
        pid = item.get("product_id")
        score = item.get("score")
        if pid is None or score is None:
            continue
        existing = best_by_product.get(pid)
        if existing is None or score > existing["score"]:
            best_by_product[pid] = item
    deduped = sorted(best_by_product.values(), key=lambda x: x["score"], reverse=True)
    return deduped[:limit]


@image_search_bp.get("/api/v1/image-search/health")
def health_check():
    """فحص Flask وQdrant ونموذج Embeddings."""

    try:
        qdrant = get_qdrant_service()
        qdrant.ensure_collection()

        embedding = get_embedding_service()
        qdrant_ready = qdrant.is_ready()
        embedding_ready = embedding.dimension == 1280
        healthy = qdrant_ready and embedding_ready

        response = {
            "healthy": healthy,
            "qdrant": qdrant_ready,
            "embedding_model": EMBEDDING_MODEL_NAME,
            "embedding_dimension": embedding.dimension,
        }

        return jsonify(response), 200 if healthy else 503
    except Exception as exc:
        logger.error(
            "Image Search health check failed; error_type=%s",
            type(exc).__name__,
        )
        return jsonify(
            {
                "healthy": False,
                "reason": "service_unavailable",
            }
        ), 503

@image_search_bp.delete(
    "/api/v1/image-search/images/<product_image_id>"
)
def delete_image(product_image_id: str):
    """حذف متجه صورة من Qdrant بطريقة قابلة لإعادة المحاولة."""

    if not re.fullmatch(r"[0-9]+", product_image_id):
        return jsonify(
            {
                "code": "invalid_ids",
                "message": "positive product_image_id is required",
                "details": [],
            }
        ), 400

    parsed_id = int(product_image_id)

    if parsed_id <= 0:
        return jsonify(
            {
                "code": "invalid_ids",
                "message": "positive product_image_id is required",
                "details": [],
            }
        ), 400

    try:
        qdrant = get_qdrant_service()
        qdrant.ensure_collection()

        existing_points = qdrant.client.retrieve(
            collection_name=qdrant.collection_name,
            ids=[parsed_id],
            with_payload=False,
            with_vectors=False,
        )

        if not existing_points:
            return jsonify(
                {
                    "product_image_id": parsed_id,
                    "deleted": False,
                }
            ), 200

        qdrant.client.delete(
            collection_name=qdrant.collection_name,
            points_selector=models.PointIdsList(
                points=[parsed_id],
            ),
            wait=True,
        )

        return jsonify(
            {
                "product_image_id": parsed_id,
                "deleted": True,
            }
        ), 200

    except Exception as exc:
        logger.error(
            "Image vector deletion failed; error_type=%s",
            type(exc).__name__,
        )
        return jsonify(
            {
                "code": "delete_failed",
                "message": "image search service is temporarily unavailable",
                "details": [],
            }
        ), 503



@image_search_bp.post("/api/v1/image-search/upload")
def upload_image():
    """توليد Embedding للصورة وتخزينه في Qdrant."""

    image = request.files.get("image")
    if image is None:
        return jsonify(
            {
                "code": "missing_image",
                "message": "image is required",
                "details": [],
            }
        ), 400

    try:
        product_image_id = int(request.form["product_image_id"])
        product_id = int(request.form["product_id"])

        if product_image_id <= 0 or product_id <= 0:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return jsonify(
            {
                "code": "invalid_ids",
                "message": ("positive product_image_id and product_id are required" ),
                "details": [],
            }
        ), 400

    image_bytes = image.read()

    try:
        _validate_image(image_bytes)
    except ValueError as exc:
        return jsonify(
            {
                "code": "invalid_image",
                "message": str(exc),
                "details": [],
            }
        ), 400

    try:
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
            wait=True,

        )

        return jsonify(
            {
                "product_image_id": product_image_id,
                "product_id": product_id,
                "indexed": True,
            }
        ), 200
    except Exception as exc:
        logger.error(
            "Image indexing failed; error_type=%s",
            type(exc).__name__,
        )
        return jsonify(
            {
                "code": "upload_failed",
                "message": "image indexing is temporarily unavailable",
                "details": [],
            }
        ), 503


@image_search_bp.post("/api/v1/image-search/search")
def search_images():
    """البحث عن الصور الأقرب في Qdrant."""

    image = request.files.get("image")
    if image is None:
        return jsonify(
            {
                "code": "missing_image",
                "message": "image is required",
                "details": [],
            }
        ), 400

    try:
        dedup_raw = request.form.get("deduplicate_products")
        if dedup_raw is None:
            dedup_raw = request.form.get("unique_products")
        if dedup_raw is None:
            dedup_raw = request.args.get("deduplicate_products") or request.args.get("unique_products")

        options_payload = {
            "top_k": request.form.get("top_k", 5),
            "score_threshold": request.form.get("score_threshold"),
        }
        if dedup_raw is not None:
            options_payload["deduplicate_products"] = dedup_raw

        options = SearchOptions.model_validate(options_payload)

    except ValidationError as exc:
        return jsonify(
            {
                "code": "invalid_search_options",
                "message": (
                    "top_k must be an integer between 1 and 20; "
                    "score_threshold must be between 0.0 and 1.0; "
                    "deduplicate_products must be a boolean"
                ),

                "details": exc.errors(),
            }
        ), 400

    image_bytes = image.read()

    try:
        _validate_image(image_bytes)
    except ValueError as exc:
        return jsonify(
            {
                "code": "invalid_image",
                "message": str(exc),
                "details": [],
            }
        ), 400

    try:
        vector = get_embedding_service().embed(image_bytes)

        qdrant = get_qdrant_service()
        qdrant.ensure_collection()
        query_limit = (
            min(max(options.top_k * 4, options.top_k), 100)
            if options.deduplicate_products
            else options.top_k
        )
        query_kwargs = {
             "collection_name": qdrant.collection_name,
             "query": vector,
             "limit": query_limit,
             "with_payload": True,
        }
        effective_threshold = (
            options.score_threshold
            if options.score_threshold is not None
            else get_default_score_threshold()
        )
        if effective_threshold is not None:
            query_kwargs["score_threshold"] = effective_threshold

        response = qdrant.client.query_points(**query_kwargs)

        raw_results = []
        for point in response.points:
            point_payload = point.payload or {}
            product_id = point_payload.get("product_id")
            if product_id is None:
                continue
            raw_results.append(
                {
                    "product_image_id": point_payload.get("product_image_id"),
                    "product_id": product_id,
                    "score": point.score,
                }
            )

        results = (
            _deduplicate_results_by_product(raw_results, options.top_k)
            if options.deduplicate_products
            else raw_results
        )

        return jsonify({"results": results}), 200
    except Exception as exc:
        logger.error(
            "Image search failed; error_type=%s",
            type(exc).__name__,
        )
        return jsonify(
            {
                "code": "search_failed",
                "message": "image search service is temporarily unavailable",
                "details": [],
            }
        ), 503
