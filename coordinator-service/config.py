"""إعدادات خدمة المنسق الذكي."""

import os

from dotenv import load_dotenv

load_dotenv()

COORDINATOR_TIMEOUT = int(
    os.getenv("COORDINATOR_TIMEOUT", "60")
)

LLM_PROVIDER = os.getenv(
    "LLM_PROVIDER",
    "gemini",
)

LLM_MODEL_NAME = os.getenv(
    "LLM_MODEL_NAME",
    "pending-model",
)

GOOGLE_API_KEY = os.getenv(
    "GOOGLE_API_KEY",
    "",
)

FLASK_HOST = os.getenv(
    "FLASK_HOST",
    "0.0.0.0",
)

FLASK_PORT = int(
    os.getenv("FLASK_PORT", "5002")
)
