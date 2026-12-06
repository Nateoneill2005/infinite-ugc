"""Proxy B-roll editor API/storage to an optional Node sidecar.

Infinite UGC serves the React UI; clip upload, FFmpeg render, and Prisma DB
live on the standalone B-roll Express app (default http://127.0.0.1:3001).
"""
from __future__ import annotations

import os
from urllib.parse import urljoin

import requests
from flask import Response, jsonify, request

BROLL_SERVER_URL = (
    os.environ.get("BROLL_SERVER_URL", "http://127.0.0.1:3001").rstrip("/")
)
BROLL_PROXY_TIMEOUT = int(os.environ.get("BROLL_PROXY_TIMEOUT", "300"))


def check_broll_server_health() -> dict:
    """Ping the B-roll Node server (non-throwing)."""
    try:
        resp = requests.get(f"{BROLL_SERVER_URL}/api/health", timeout=5)
        ok = resp.status_code == 200
        body = resp.json() if ok else {}
        return {
            "ok": ok,
            "url": BROLL_SERVER_URL,
            "status": body.get("status", "ok" if ok else "error"),
        }
    except requests.RequestException as exc:
        return {
            "ok": False,
            "url": BROLL_SERVER_URL,
            "status": "offline",
            "detail": str(exc)[:200],
        }


def _forward(subpath: str, *, strip_prefix: str, upstream_prefix: str) -> Response:
    """Forward the current Flask request to the B-roll Node server."""
    upstream = urljoin(
        f"{BROLL_SERVER_URL}/",
        f"{upstream_prefix}/{subpath}".lstrip("/"),
    )
    if request.query_string:
        upstream = f"{upstream}?{request.query_string.decode()}"

    headers = {
        k: v
        for k, v in request.headers
        if k.lower() not in {"host", "content-length", "connection"}
    }

    try:
        resp = requests.request(
            method=request.method,
            url=upstream,
            headers=headers,
            data=request.get_data(),
            cookies=request.cookies,
            allow_redirects=False,
            timeout=BROLL_PROXY_TIMEOUT,
        )
    except requests.RequestException as exc:
        return jsonify(
            {
                "error": "B-roll server unavailable. Start the Node server (see BROLL_SERVER_URL).",
                "detail": str(exc),
            }
        ), 502

    excluded = {"content-encoding", "content-length", "transfer-encoding", "connection"}
    response_headers = [
        (k, v) for k, v in resp.headers.items() if k.lower() not in excluded
    ]
    return Response(resp.content, resp.status_code, response_headers)


def proxy_broll_api(subpath: str = "") -> Response:
    return _forward(subpath, strip_prefix="/broll-api", upstream_prefix="api")


def proxy_broll_storage(subpath: str = "") -> Response:
    return _forward(subpath, strip_prefix="/broll-storage", upstream_prefix="storage")
