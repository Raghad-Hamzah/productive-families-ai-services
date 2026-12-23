"""نقطة تشغيل خدمة المنسق الذكي."""

from flask import Flask

from internal_auth import register_internal_auth

from routes.coordinator import coordinator_bp


def create_app() -> Flask:
    """إنشاء تطبيق Flask الخاص بالمنسق."""
    app = Flask(__name__)
    app.register_blueprint(coordinator_bp)
    register_internal_auth(
        app,
        health_path={"/health", "/api/v1/coordinator/health"},
    )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002)
