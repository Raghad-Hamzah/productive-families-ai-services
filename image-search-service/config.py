"""إعدادات خدمة البحث بالصورة."""

import os


QDRANT_URL = os.getenv(
    "QDRANT_URL",
    "http://qdrant:6333",
)

QDRANT_COLLECTION = os.getenv(
    "QDRANT_COLLECTION",
    "product_images",
)

EMBEDDING_MODEL_NAME = os.getenv(
    "EMBEDDING_MODEL_NAME",
    "CLIP-ViT-B-16+ConvNeXt-Tiny",
)


def get_default_score_threshold() -> float | None:
    """إرجاع عتبة التشابه الافتراضية عند عدم تمريرها في الطلب."""
    raw = os.getenv("DEFAULT_SCORE_THRESHOLD", "0.52").strip()
    if not raw:
        return None
    value = float(raw)
    if not (0.0 <= value <= 1.0):
        raise ValueError("DEFAULT_SCORE_THRESHOLD must be between 0.0 and 1.0")
    return value


IMAGE_SEARCH_TIMEOUT = int(
    os.getenv("IMAGE_SEARCH_TIMEOUT", "30")
)

FLASK_HOST = os.getenv(
    "FLASK_HOST",
    "0.0.0.0",
)

FLASK_PORT = int(
    os.getenv("FLASK_PORT", "5000")
)
