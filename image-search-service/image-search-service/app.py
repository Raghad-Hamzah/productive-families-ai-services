"""نقطة تشغيل خدمة البحث بالصورة."""


def create_app():
    """إنشاء تطبيق الخدمة."""
    return None


if __name__ == "__main__":
    app = create_app()
    if app is not None:
        app.run(host="0.0.0.0", port=5000)
