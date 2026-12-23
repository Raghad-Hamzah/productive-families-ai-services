from __future__ import annotations

import hmac
import os
from collections.abc import Iterable

from flask import Flask, jsonify, request


def register_internal_auth(
    app: Flask,
    health_path: str | Iterable[str],
) -> None:
    """Protect service routes when an internal token is configured."""
    exempt_paths = (
        {health_path}
        if isinstance(health_path, str)
        else set(health_path)
    )

    @app.before_request
    def require_internal_service_key():
        if request.path in exempt_paths:
            return None

        expected = os.getenv("AI_INTERNAL_TOKEN", "").strip()
        if not expected:
            return None

        supplied = request.headers.get("X-Internal-Service-Key", "")
        if not hmac.compare_digest(
            supplied.encode("utf-8"),
            expected.encode("utf-8"),
        ):
            return jsonify(
                {
                    "code": "unauthorized",
                    "message": "valid internal service key is required",
                    "details": [],
                }
            ), 401

        return None
