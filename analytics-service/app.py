"""نقطة تشغيل خدمة التحليلات والتوصيات."""

from flask import Flask

from internal_auth import register_internal_auth

from routes.analytics import analytics_bp


def create_app() -> Flask:
    """إنشاء تطبيق Flask الخاص بخدمة التحليلات."""
    app = Flask(__name__)
    app.register_blueprint(analytics_bp)
    register_internal_auth(app, health_path="/api/v1/analytics/health")

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
