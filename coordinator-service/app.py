"""نقطة تشغيل خدمة المنسق الذكي."""

from flask import Flask

from routes.coordinator import coordinator_bp


def create_app() -> Flask:
    """إنشاء تطبيق Flask الخاص بالمنسق."""
    app = Flask(__name__)
    app.register_blueprint(coordinator_bp)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002)
