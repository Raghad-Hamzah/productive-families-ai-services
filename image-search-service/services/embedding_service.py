"""استخراج متجهات الصور باستخدام EfficientNet-B0."""

from __future__ import annotations
import threading
from io import BytesIO

import torch
from PIL import Image
from torchvision.models import EfficientNet_B0_Weights, efficientnet_b0


class EmbeddingService:
    """تحميل EfficientNet-B0 وتحويل الصور إلى متجهات."""

    def __init__(self) -> None:
        weights = EfficientNet_B0_Weights.DEFAULT
        model = efficientnet_b0(weights=weights)
        model.classifier = torch.nn.Identity()
        model.eval()

        self.model = model
        self.transform = weights.transforms()
        self.dimension = 1280

    def embed(self, image_bytes: bytes) -> list[float]:
        """تحويل بيانات الصورة إلى متجه رقمي."""
        image = Image.open(BytesIO(image_bytes)).convert("RGB")
        tensor = self.transform(image).unsqueeze(0)

        with torch.inference_mode():
            vector = self.model(tensor)[0]

        return vector.cpu().tolist()


_embedding_service: EmbeddingService | None = None
_embedding_service_lock = threading.Lock()

def get_embedding_service() -> EmbeddingService:
    """إرجاع نسخة واحدة مشتركة من خدمة الـ Embeddings."""
    global _embedding_service

    if _embedding_service is None:
        with _embedding_service_lock:
            if _embedding_service is None:
                _embedding_service = EmbeddingService()

    return _embedding_service
