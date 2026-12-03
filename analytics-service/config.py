"""إعدادات خدمة التحليلات والتوصيات."""

import os


ANALYTICS_TIMEOUT = int(
    os.getenv("ANALYTICS_TIMEOUT", "30")
)

SUMMARY_MODEL_NAME = os.getenv(
    "SUMMARY_MODEL_NAME",
    "pending-model",
)

FLASK_HOST = os.getenv(
    "FLASK_HOST",
    "0.0.0.0",
)

FLASK_PORT = int(
    os.getenv("FLASK_PORT", "5001")
)
