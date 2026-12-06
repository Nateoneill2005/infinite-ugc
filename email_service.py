"""Email service — transactional emails via Resend (or console fallback in dev).

Setup:
- Set RESEND_API_KEY env var to enable real email delivery
- Set EMAIL_FROM env var for sender address (default: noreply@dramastudio.ai)

Without RESEND_API_KEY, emails are logged to console (dev mode).
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except Exception:
    pass

RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
EMAIL_FROM = os.environ.get("EMAIL_FROM", "Drama Studio <noreply@dramastudio.ai>")
APP_NAME = os.environ.get("APP_NAME", "Drama Studio")
APP_URL = os.environ.get("APP_URL", "http://localhost:5173")

_IS_PROD = bool(RESEND_API_KEY)


# ── Templates ─────────────────────────────────────────────────────

TEMPLATES: dict[str, dict[str, str]] = {
    "welcome": {
        "subject": f"Welcome to {APP_NAME} 🎬",
        "html": """
<div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px;">
  <h1 style="color: #1a1a2e; font-size: 24px;">Welcome to {app_name}, {name}!</h1>
  <p style="color: #444; font-size: 16px; line-height: 1.6;">
    Your account is ready. Here's what you can do:
  </p>
  <ul style="color: #444; font-size: 15px; line-height: 1.8;">
    <li>Generate AI video scripts in seconds</li>
    <li>Create UGC-style content with AI avatars</li>
    <li>Build ad carousels for any platform</li>
    <li>Manage clients and white-label your brand</li>
  </ul>
  <a href="{app_url}" style="display: inline-block; background: linear-gradient(135deg, #667eea, #764ba2); color: white; padding: 14px 28px; border-radius: 8px; text-decoration: none; font-weight: 600; margin-top: 16px;">
    Open {app_name} →
  </a>
  <p style="color: #888; font-size: 13px; margin-top: 32px;">
    Questions? Reply to this email — we read every message.
  </p>
</div>
""",
    },
    "password_reset": {
        "subject": f"Reset your {APP_NAME} password",
        "html": """
<div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px;">
  <h1 style="color: #1a1a2e; font-size: 24px;">Reset your password</h1>
  <p style="color: #444; font-size: 16px; line-height: 1.6;">
    Someone requested a password reset for your {app_name} account. If this was you, click below:
  </p>
  <a href="{reset_url}" style="display: inline-block; background: linear-gradient(135deg, #667eea, #764ba2); color: white; padding: 14px 28px; border-radius: 8px; text-decoration: none; font-weight: 600; margin-top: 16px;">
    Reset Password →
  </a>
  <p style="color: #888; font-size: 13px; margin-top: 32px;">
    This link expires in 1 hour. If you didn't request this, you can safely ignore this email.
  </p>
</div>
""",
    },
    "usage_alert": {
        "subject": f"[{APP_NAME}] You're approaching your usage limit",
        "html": """
<div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px;">
  <h1 style="color: #1a1a2e; font-size: 24px;">Usage Alert ⚠️</h1>
  <p style="color: #444; font-size: 16px; line-height: 1.6;">
    You've used <strong>{usage_percent}%</strong> of your {plan} plan's monthly quota.
  </p>
  <table style="width: 100%; border-collapse: collapse; margin: 16px 0;">
    <tr><td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Episodes</td><td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: 600;">{episodes_used} / {episodes_limit}</td></tr>
    <tr><td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Creatives</td><td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: 600;">{creatives_used} / {creatives_limit}</td></tr>
    <tr><td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">AI Cost</td><td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: 600;">${cost_used} / ${cost_limit}</td></tr>
  </table>
  <a href="{app_url}/settings" style="display: inline-block; background: linear-gradient(135deg, #667eea, #764ba2); color: white; padding: 14px 28px; border-radius: 8px; text-decoration: none; font-weight: 600;">
    Upgrade Plan →
  </a>
</div>
""",
    },
    "invoice_receipt": {
        "subject": f"[{APP_NAME}] Payment receipt — ${{amount}}",
        "html": """
<div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; max-width: 600px; margin: 0 auto; padding: 40px 20px;">
  <h1 style="color: #1a1a2e; font-size: 24px;">Payment Received ✓</h1>
  <p style="color: #444; font-size: 16px; line-height: 1.6;">
    Thanks for your payment, {name}!
  </p>
  <table style="width: 100%; border-collapse: collapse; margin: 16px 0;">
    <tr><td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Plan</td><td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: 600;">{plan}</td></tr>
    <tr><td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Amount</td><td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: 600;">${amount}</td></tr>
    <tr><td style="padding: 8px; border-bottom: 1px solid #eee; color: #666;">Period</td><td style="padding: 8px; border-bottom: 1px solid #eee; font-weight: 600;">{period_start} — {period_end}</td></tr>
  </table>
  <p style="color: #888; font-size: 13px; margin-top: 32px;">
    Manage your subscription in <a href="{app_url}/settings">Settings</a>.
  </p>
</div>
""",
    },
}


# ── Send function ─────────────────────────────────────────────────

def send_email(to: str, template: str, data: dict[str, Any] | None = None) -> bool:
    """Send a transactional email.

    Args:
        to: Recipient email address
        template: Template key from TEMPLATES dict
        data: Variables to interpolate into the template

    Returns:
        True if sent successfully
    """
    tmpl = TEMPLATES.get(template)
    if not tmpl:
        print(f"[EMAIL] Unknown template: {template}")
        return False

    merge_data = {
        "app_name": APP_NAME,
        "app_url": APP_URL,
        **(data or {}),
    }

    subject = tmpl["subject"].format(**merge_data) if "{" in tmpl["subject"] else tmpl["subject"]
    html = tmpl["html"].format(**merge_data)

    if not _IS_PROD:
        print(f"[EMAIL-DEV] To: {to}")
        print(f"[EMAIL-DEV] Subject: {subject}")
        print(f"[EMAIL-DEV] Template: {template}")
        print(f"[EMAIL-DEV] Data: {merge_data}")
        print("-" * 40)
        return True

    try:
        import resend
        resend.api_key = RESEND_API_KEY
        resend.Emails.send({
            "from": EMAIL_FROM,
            "to": [to],
            "subject": subject,
            "html": html,
        })
        return True
    except Exception as e:
        print(f"[EMAIL] Send failed to {to}: {e}")
        return False


# ── Convenience functions ─────────────────────────────────────────

def send_welcome(email: str, name: str) -> bool:
    return send_email(email, "welcome", {"name": name or "there"})


def send_password_reset(email: str, reset_url: str) -> bool:
    return send_email(email, "password_reset", {"reset_url": reset_url})


def send_usage_alert(email: str, data: dict) -> bool:
    return send_email(email, "usage_alert", data)


def send_invoice_receipt(email: str, data: dict) -> bool:
    return send_email(email, "invoice_receipt", data)
