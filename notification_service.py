"""Outbound alerts — Telegram (bot API), Discord & Slack (incoming webhooks)."""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

import requests

import database as db

TELEGRAM_BOT_TOKEN = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()

PROVIDER_META = {
    "telegram": {
        "name": "Telegram",
        "description": "DMs, groups, supergroups, and forum topics via your bot.",
        "requires_env": ["TELEGRAM_BOT_TOKEN"],
        "config_fields": [
            {
                "key": "chat_id",
                "label": "Chat ID",
                "required": True,
                "help": "User/group/supergroup ID. Message @userinfobot or add the bot to a group and use getUpdates.",
            },
            {
                "key": "message_thread_id",
                "label": "Topic ID (forum groups)",
                "required": False,
                "help": "For forum supergroups: message_thread_id from the topic URL or Telegram API.",
            },
            {
                "key": "parse_mode",
                "label": "Parse mode",
                "required": False,
                "help": "Optional: HTML or Markdown for formatted messages.",
            },
        ],
    },
    "discord": {
        "name": "Discord",
        "description": "Post to a channel via a Discord webhook URL.",
        "requires_env": [],
        "config_fields": [
            {
                "key": "webhook_url",
                "label": "Webhook URL",
                "required": True,
                "help": "Server Settings → Integrations → Webhooks → New Webhook → Copy URL.",
            },
        ],
    },
    "slack": {
        "name": "Slack",
        "description": "Post to a channel via a Slack incoming webhook.",
        "requires_env": [],
        "config_fields": [
            {
                "key": "webhook_url",
                "label": "Incoming webhook URL",
                "required": True,
                "help": "Slack app → Incoming Webhooks → Add to Slack → copy URL (hooks.slack.com/...).",
            },
        ],
    },
}

EVENT_LABELS = {
    "episode.done": "Episode finished",
    "episode.failed": "Episode failed",
    "batch.done": "UGC batch finished",
    "batch.failed": "UGC batch failed",
    "operator.done": "Operator run finished",
    "operator.failed": "Operator run failed",
    "credits.low": "Credits low (optional)",
}


def _events_match(events_raw: str, event: str) -> bool:
    try:
        events = json.loads(events_raw or "[]")
    except (json.JSONDecodeError, TypeError):
        events = ["*"]
    if not isinstance(events, list):
        events = ["*"]
    if "*" in events:
        return True
    return event in events


def _send_telegram(config: dict, text: str) -> tuple[bool, str | None]:
    if not TELEGRAM_BOT_TOKEN:
        return False, "TELEGRAM_BOT_TOKEN not configured on server"
    chat_id = config.get("chat_id")
    if chat_id is None or str(chat_id).strip() == "":
        return False, "chat_id required"
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text[:4096],
        "disable_web_page_preview": True,
    }
    thread_id = config.get("message_thread_id")
    if thread_id is not None and str(thread_id).strip() != "":
        try:
            payload["message_thread_id"] = int(thread_id)
        except (TypeError, ValueError):
            return False, "message_thread_id must be an integer"
    parse_mode = (config.get("parse_mode") or "").strip()
    if parse_mode in ("HTML", "Markdown", "MarkdownV2"):
        payload["parse_mode"] = parse_mode
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json=payload,
            timeout=12,
        )
        data = r.json() if r.content else {}
        if r.ok and data.get("ok"):
            return True, None
        err = (data.get("description") or r.text or "Telegram API error")[:500]
        return False, err
    except Exception as exc:
        return False, str(exc)[:500]


def _send_discord(config: dict, text: str) -> tuple[bool, str | None]:
    url = (config.get("webhook_url") or "").strip()
    if not url.startswith("https://discord.com/api/webhooks/") and not url.startswith(
        "https://discordapp.com/api/webhooks/"
    ):
        return False, "Invalid Discord webhook URL"
    try:
        r = requests.post(url, json={"content": text[:2000]}, timeout=12)
        if r.status_code in (200, 204):
            return True, None
        return False, (r.text or f"HTTP {r.status_code}")[:500]
    except Exception as exc:
        return False, str(exc)[:500]


def _send_slack(config: dict, text: str) -> tuple[bool, str | None]:
    url = (config.get("webhook_url") or "").strip()
    if not url.startswith("https://hooks.slack.com/"):
        return False, "Invalid Slack webhook URL"
    try:
        r = requests.post(url, json={"text": text[:4000]}, timeout=12)
        if r.status_code == 200 and r.text.strip() == "ok":
            return True, None
        if r.ok:
            return True, None
        return False, (r.text or f"HTTP {r.status_code}")[:500]
    except Exception as exc:
        return False, str(exc)[:500]


def send_to_channel(channel: dict, text: str) -> tuple[bool, str | None]:
    """Send a single message to one channel row."""
    provider = (channel.get("provider") or "").strip().lower()
    try:
        config = json.loads(channel.get("config_json") or "{}")
    except (json.JSONDecodeError, TypeError):
        config = {}
    if provider == "telegram":
        return _send_telegram(config, text)
    if provider == "discord":
        return _send_discord(config, text)
    if provider == "slack":
        return _send_slack(config, text)
    return False, f"Unknown provider: {provider}"


def send_test_message(channel: dict) -> tuple[bool, str | None]:
    label = channel.get("label") or channel.get("provider") or "channel"
    text = f"✅ Infinite UGC test alert — {label}\nIf you see this, notifications are wired correctly."
    return send_to_channel(channel, text)


def _dispatch_channel(channel_id: int, text: str) -> None:
    ch = db.get_notification_channel_by_id(channel_id)
    if not ch or not ch.get("enabled"):
        return
    ok, err = send_to_channel(ch, text)
    if ok:
        db.mark_notification_channel_sent(channel_id, error=None)
    else:
        db.mark_notification_channel_sent(channel_id, error=err)


def send_notification(
    user_id: int,
    event: str,
    message: str,
    payload: dict | None = None,
) -> None:
    """Fan-out to all enabled channels for user_id matching event (background threads)."""
    if not user_id:
        return
    channels = db.get_active_notification_channels_for_event(user_id, event)
    if not channels:
        return
    extra = ""
    if payload:
        try:
            extra = "\n" + json.dumps(payload, indent=None)[:800]
        except (TypeError, ValueError):
            extra = ""
    text = f"*{event}*\n{message}{extra}"

    for ch in channels:
        cid = ch["id"]
        threading.Thread(
            target=_dispatch_channel,
            args=(cid, text),
            daemon=True,
        ).start()
