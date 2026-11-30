"""إعدادات خدمة المنسق الذكي."""

import os


COORDINATOR_TIMEOUT = int(
    os.getenv("COORDINATOR_TIMEOUT", "60")
)

LLM_MODEL_NAME = os.getenv(
    "LLM_MODEL_NAME",
    "pending-model",
)

LLM_BASE_URL = os.getenv(
    "LLM_BASE_URL",
    "http://host.docker.internal:11434",
 )

FLASK_HOST = os.getenv(
    "FLASK_HOST",
    "0.0.0.0",
)

FLASK_PORT = int(
    os.getenv("FLASK_PORT", "5002")
)
