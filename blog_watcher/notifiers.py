"""
Delivers messages to you.

A channel is switched on by setting its environment variables:

    ntfy      NTFY_TOPIC
    Telegram  TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID

To add a channel (Discord, Slack, email), write a function that accepts
(heading, title, url) and register it in configured_notifiers().
"""

import logging
import os
from functools import partial

from . import http

log = logging.getLogger(__name__)


def _ntfy(topic, heading, title, url):
    payload = {"topic": topic, "title": heading, "message": title}
    if url:
        payload["click"] = url
    http.post_json("https://ntfy.sh", payload)


def _telegram(token, chat_id, heading, title, url):
    text = f"{heading}\n{title}"
    if url:
        text += f"\n{url}"
    http.post_json(f"https://api.telegram.org/bot{token}/sendMessage",
                   {"chat_id": chat_id, "text": text})


def configured_notifiers() -> list:
    """
    Build the list of channels that have credentials set.

    Raises:
        RuntimeError: if no channel is configured.
    """
    channels = []
    if topic := os.getenv("NTFY_TOPIC"):
        channels.append(partial(_ntfy, topic))
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if token and chat_id:
        channels.append(partial(_telegram, token, chat_id))
    if not channels:
        raise RuntimeError(
            "Set NTFY_TOPIC, or TELEGRAM_BOT_TOKEN "
            "and TELEGRAM_CHAT_ID"
        )
    return channels


def send(channels: list, heading: str, title: str, url: str) -> bool:
    """
    Send one message through every channel.

    A failing channel is logged and does not block the others.

    Returns:
        True if at least one channel delivered the message.
    """
    delivered = False
    for channel in channels:
        try:
            channel(heading, title, url)
            delivered = True
        except OSError as error:
            # Only the error is logged: URLs can contain secret tokens.
            log.error("A notification channel failed: %s", error)
    return delivered
