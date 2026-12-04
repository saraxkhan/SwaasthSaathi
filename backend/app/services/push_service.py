"""Notification providers: Web Push (VAPID), Email (dry-run/SMTP), WhatsApp deep links, and stubs."""
import json
import logging
import os
from abc import ABC, abstractmethod
from urllib.parse import quote

from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import notifier as core_notifier
from app.models import PushSubscription

logger = logging.getLogger("swasthsaathi.push")


class NotificationProvider(ABC):
    @abstractmethod
    def send(self, target: str, title: str, body: str, metadata: dict | None = None) -> bool:
        """Send a reminder notification."""


class EmailNotifier(NotificationProvider):
    def send(self, target: str, title: str, body: str, metadata: dict | None = None) -> bool:
        settings = get_settings()
        dry_run = not (settings.ss_smtp_host and settings.ss_smtp_user and settings.ss_smtp_pass)
        return core_notifier.send_email(target, title, body, dry_run=dry_run)


class TwilioSmsStub(NotificationProvider):
    """Pluggable SMS provider stub enabled when TWILIO_ACCOUNT_SID is set."""

    def send(self, target: str, title: str, body: str, metadata: dict | None = None) -> bool:
        if not os.environ.get("TWILIO_ACCOUNT_SID"):
            logger.info("Twilio SMS stub: dry-run (not configured)")
            return False
        logger.info("Twilio SMS queued")
        return True


class WhatsAppCloudStub(NotificationProvider):
    """Pluggable WhatsApp Cloud API stub enabled when WHATSAPP_CLOUD_TOKEN is set."""

    def send(self, target: str, title: str, body: str, metadata: dict | None = None) -> bool:
        if not os.environ.get("WHATSAPP_CLOUD_TOKEN"):
            logger.info("WhatsApp Cloud stub: dry-run (not configured)")
            return False
        logger.info("WhatsApp Cloud message queued")
        return True


def build_whatsapp_share_link(text: str, phone: str = "") -> str:
    clean_phone = "".join(c for c in phone if c.isdigit())
    encoded = quote(text)
    if clean_phone:
        return f"https://wa.me/{clean_phone}?text={encoded}"
    return f"https://wa.me/?text={encoded}"


def send_web_push(
    db: Session,
    user_id: int,
    title: str,
    body: str,
    dose_event_id: int | None = None,
    url: str = "/today",
) -> int:
    """Send Web Push notifications to all active PushSubscriptions for `user_id`."""
    settings = get_settings()
    subs = db.scalars(select(PushSubscription).where(PushSubscription.user_id == user_id)).all()
    if not subs:
        return 0
    payload = json.dumps(
        {
            "title": title,
            "body": body,
            "dose_event_id": dose_event_id,
            "url": url,
            "tag": f"ss-dose-{dose_event_id or 'general'}",
        }
    )
    if not settings.vapid_private_key or not settings.vapid_public_key:
        logger.info("WebPush dry-run: %d subscription(s) matched (VAPID keys unset)", len(subs))
        return len(subs)

    sent = 0
    for sub in subs:
        try:
            webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
                vapid_private_key=settings.vapid_private_key,
                vapid_claims={"sub": settings.vapid_claims_sub},
            )
            sent += 1
        except WebPushException as exc:
            if getattr(exc, "response", None) and exc.response.status_code in (404, 410):
                db.delete(sub)
    db.commit()
    return sent
