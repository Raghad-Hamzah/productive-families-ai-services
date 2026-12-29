"""نماذج التحقق لطلبات البحث بالصورة."""

from pydantic import BaseModel, Field


class ImageMetadata(BaseModel):
    """بيانات آمنة اختيارية للصورة."""

    product_image_id: int = Field(gt=0)
    product_id: int = Field(gt=0)


class SearchOptions(BaseModel):
    """خيارات البحث في الصور."""

    top_k: int = Field(default=5, ge=1, le=20)
    score_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    deduplicate_products: bool = False



class SearchResult(BaseModel):
    """نتيجة صورة مشابهة."""

    product_image_id: int
    product_id: int
    score: float
