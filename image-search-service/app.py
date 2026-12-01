"""نقطة تشغيل خدمة البحث بالصورة."""

from flask import Flask

from routes.image_search import image_search_bp


def create_app() -> Flask:
    """إنشاء تطبيق Flask الخاص بخدمة البحث بالصورة."""
    app = Flask(__name__)
    app.register_blueprint(image_search_bp)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
