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
    "pending-model",
)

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
