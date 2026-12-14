"""عميل Qdrant لخدمة البحث بالصورة."""

from __future__ import annotations
import threading
from qdrant_client import QdrantClient
from qdrant_client.http import models

from config import (
    IMAGE_SEARCH_TIMEOUT,
    QDRANT_COLLECTION,
    QDRANT_URL,
 )


class QdrantService:
    """إدارة الاتصال وCollection الخاصة بصور المنتجات."""

    def __init__(self) -> None:
        self.client = QdrantClient(
            url=QDRANT_URL,
            timeout=IMAGE_SEARCH_TIMEOUT,
        )
        self.collection_name = QDRANT_COLLECTION
        self.vector_size = 1280

    def ensure_collection(self) -> None:
        """إنشاء Collection إذا لم تكن موجودة."""

        collections = self.client.get_collections().collections
        names = {collection.name for collection in collections}

        if self.collection_name not in names:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=self.vector_size,
                    distance=models.Distance.COSINE,
                ),
            )

    def is_ready(self) -> bool:
        """التحقق من إمكانية الوصول إلى Qdrant."""

        try:
            self.client.get_collections()
            return True
        except Exception:
            return False


_qdrant_service: QdrantService | None = None
_qdrant_service_lock = threading.Lock()


def get_qdrant_service() -> QdrantService:
    """إرجاع نسخة مشتركة من خدمة Qdrant."""

    global _qdrant_service

    if _qdrant_service is None:
        with _qdrant_service_lock:
            if _qdrant_service is None:
                _qdrant_service = QdrantService()

    return _qdrant_service