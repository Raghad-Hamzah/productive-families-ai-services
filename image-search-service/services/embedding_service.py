"""استخراج متجهات الصور عبر دمج CLIP ViT-B-16 وConvNeXt-Tiny ببعد 1280."""

from __future__ import annotations

import os
import threading
import urllib.request
from io import BytesIO
from pathlib import Path

import open_clip
import torch
import torch.nn.functional as F
from PIL import Image, ImageOps
from torchvision.models import ConvNeXt_Tiny_Weights, convnext_tiny


CLIP_WEIGHTS_URL = (
    "https://openaipublic.azureedge.net/clip/models/"
    "5806e77cd80f8b59890b7e101eabd078d9fb84e6937f9e85e4ecb61988df416f/"
    "ViT-B-16.pt"
)
CLIP_WEIGHT = 0.55
CONVNEXT_WEIGHT = 0.45


def _ensure_clip_checkpoint() -> Path:
    cache_dir = Path(os.getenv("CLIP_CACHE_DIR", "/root/.cache/clip"))
    cache_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_path = cache_dir / "ViT-B-16.pt"
    if not checkpoint_path.exists():
        tmp_path = cache_dir / "ViT-B-16.pt.tmp"
        urllib.request.urlretrieve(CLIP_WEIGHTS_URL, tmp_path)
        tmp_path.replace(checkpoint_path)
    return checkpoint_path


class EmbeddingService:
    """نموذج هجين دلالي وبصري محايد للألوان لتحويل الصور إلى متجه 1280."""

    def __init__(self) -> None:
        clip_checkpoint = _ensure_clip_checkpoint()
        clip_model, _, clip_transform = open_clip.create_model_and_transforms(
            "ViT-B-16",
            pretrained=str(clip_checkpoint),
        )
        clip_model.eval()

        cn_weights = ConvNeXt_Tiny_Weights.DEFAULT
        cn_model = convnext_tiny(weights=cn_weights)
        cn_model.classifier[2] = torch.nn.Identity()
        cn_model.eval()

        self.clip_model = clip_model
        self.clip_transform = clip_transform
        self.cn_model = cn_model
        self.cn_transform = cn_weights.transforms()
        self.dimension = 1280

    def embed(self, image_bytes: bytes) -> list[float]:
        """تحويل الصورة إلى متجه هجين معياري (RGB + نسخ محايدة للألوان)."""
        with Image.open(BytesIO(image_bytes)) as raw_image:
            image = ImageOps.exif_transpose(raw_image).convert("RGB")

        gray = ImageOps.autocontrast(ImageOps.grayscale(image)).convert("RGB")
        views = [
            image,
            ImageOps.mirror(image),
            gray,
            ImageOps.mirror(gray),
        ]

        with torch.inference_mode():
            clip_batch = torch.stack([self.clip_transform(v) for v in views])
            clip_features = F.normalize(
                self.clip_model.encode_image(clip_batch),
                dim=1,
            ).mean(dim=0)
            clip_vector = F.normalize(clip_features, dim=0)

            cn_batch = torch.stack([self.cn_transform(v) for v in views])
            cn_features = F.normalize(self.cn_model(cn_batch), dim=1).mean(dim=0)
            cn_vector = F.normalize(cn_features, dim=0)

        hybrid = torch.cat(
            [
                (CLIP_WEIGHT ** 0.5) * clip_vector,
                (CONVNEXT_WEIGHT ** 0.5) * cn_vector,
            ],
            dim=0,
        )
        return F.normalize(hybrid, dim=0).cpu().tolist()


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
