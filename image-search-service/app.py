"""نقطة تشغيل خدمة البحث بالصورة."""

from flask import Flask, jsonify


def create_app() -> Flask:
    """إنشاء تطبيق Flask الخاص بخدمة البحث بالصورة."""
    app = Flask(__name__)

    @app.get("/api/v1/image-search/health")
    def health_check():
        """
        فحص مؤقت للخدمة.

        سيصبح الفحص حقيقيًا بعد إضافة Qdrant ونموذج Embeddings.
        """
        return jsonify(
            {
                "healthy": False,
                "reason": "service dependencies are not configured yet",
            }
        ), 503

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
