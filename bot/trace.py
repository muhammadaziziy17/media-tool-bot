"""Har bir kelgan xabar/tugmani va unga ketgan vaqtni logga yozadi."""

import logging
import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.dispatcher.event.bases import UNHANDLED
from aiogram.types import CallbackQuery, Message, TelegramObject

log = logging.getLogger("bot.trace")


def _describe(event: TelegramObject) -> str:
    if isinstance(event, CallbackQuery):
        return f"tugma '{event.data}'"
    if not isinstance(event, Message):
        return type(event).__name__

    parts = [f"xabar:{event.content_type}"]
    media = event.video or event.audio or event.document or event.video_note or event.animation or event.voice
    if media is not None:
        if getattr(media, "file_size", None):
            parts.append(f"{media.file_size / 1024 / 1024:.1f}MB")
        if getattr(media, "duration", None):
            parts.append(f"{media.duration}s")
        if getattr(media, "width", None):
            parts.append(f"{media.width}x{media.height}")
        if getattr(media, "mime_type", None):
            parts.append(media.mime_type)
        if getattr(media, "file_name", None):
            parts.append(repr(media.file_name))
    elif event.photo:
        parts.append(f"{event.photo[-1].width}x{event.photo[-1].height}")
    text = event.text or event.caption
    if text:
        parts.append(repr(text[:120]))
    if event.reply_to_message:
        parts.append(f"reply->{event.reply_to_message.content_type}")
    return " ".join(parts)


class TraceMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        who = user.id if user else "?"
        what = _describe(event)
        log.info("KIRDI | user=%s | %s", who, what)
        started = time.perf_counter()
        try:
            result = await handler(event, data)
        except Exception:
            log.exception("XATO | user=%s | %s | %.0f ms", who, what, (time.perf_counter() - started) * 1000)
            raise
        note = " | handler topilmadi" if result is UNHANDLED else ""
        log.info("JAVOB | user=%s | %s | %.0f ms%s", who, what, (time.perf_counter() - started) * 1000, note)
        return result
