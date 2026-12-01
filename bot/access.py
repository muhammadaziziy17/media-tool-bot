"""Botdan faqat ruxsat berilgan foydalanuvchilar foydalana oladi (ALLOWED_USERS)."""

import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, User

from .config import ADMIN_CONTACT, ALLOWED_USERS

log = logging.getLogger(__name__)

DENIED = (
    "Kechirasiz, siz botdan foydalana olmaysiz.\n"
    f"Ruxsat olish uchun {ADMIN_CONTACT} ga yozing."
)


class AccessMiddleware(BaseMiddleware):
    """Ro'yxatda yo'q foydalanuvchining xabari handlerlarga yetib bormaydi."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user: User | None = data.get("event_from_user")
        if user is not None and user.id in ALLOWED_USERS:
            return await handler(event, data)

        log.info("Ruxsatsiz urinish: id=%s", user.id if user else None)
        if isinstance(event, Message):
            await event.answer(DENIED)
        elif isinstance(event, CallbackQuery):
            await event.answer(DENIED, show_alert=True)
        return None
