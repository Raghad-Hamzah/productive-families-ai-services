"""نقطة تشغيل خدمة التحليلات والتوصيات."""

from flask import Flask

from routes.analytics import analytics_bp


def create_app() -> Flask:
    """إنشاء تطبيق Flask الخاص بخدمة التحليلات."""
    app = Flask(__name__)
    app.register_blueprint(analytics_bp)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
