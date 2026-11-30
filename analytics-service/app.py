"""نقطة تشغيل خدمة التحليلات والتوصيات."""

from flask import Flask, jsonify


def create_app() -> Flask:
    """إنشاء تطبيق Flask الخاص بخدمة التحليلات."""
    app = Flask(__name__)

    @app.get("/api/v1/analytics/health")
    def health_check():
        """فحص مؤقت حتى تجهيز محرك التلخيص."""
        return jsonify(
            {
                "healthy": False,
                "reason": "analytics dependencies are not configured yet",
            }
        ), 503

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
