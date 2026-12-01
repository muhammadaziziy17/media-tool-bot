"""Audio tahriri: muqova rasmi, nomi va ijrochisini o'zgartirish."""

import re
from contextlib import suppress

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, FSInputFile, Message
from aiogram.utils.text_decorations import html_decoration

from .. import ffmpeg, phrases
from ..config import TG_DOWNLOAD_LIMIT
from ..errors import UserError
from .common import AUDIO_KB, TOO_BIG_TO_DOWNLOAD, job, safe_filename, stem

router = Router(name="audio")

IS_AUDIO = F.audio | F.document.mime_type.startswith("audio/")
IS_IMAGE = F.photo | F.document.mime_type.startswith("image/")
IS_PLAIN_TEXT = F.text & ~F.text.startswith("/")

# Ba'zi telefonlar ijrochi o'rniga shunday "bo'sh" qiymat yozib qo'yadi.
_PLACEHOLDERS = {"<unknown>", "unknown", "unknown artist"}


class Edit(StatesGroup):
    waiting_photo = State()
    waiting_title = State()
    waiting_artist = State()


def _real(value: str | None) -> str | None:
    value = (value or "").strip()
    return None if not value or value.lower() in _PLACEHOLDERS else value


def audio_source(message: Message | None) -> dict | None:
    """Xabardagi audio haqida FSM xotirasida saqlasa bo'ladigan ma'lumot."""
    if message is None:
        return None
    if message.audio:
        audio = message.audio
        return {
            "file_id": audio.file_id,
            "size": audio.file_size,
            "title": _real(audio.title) or stem(audio.file_name),
            "performer": _real(audio.performer),
            "duration": audio.duration,
        }
    document = message.document
    if document and (document.mime_type or "").startswith("audio/"):
        return {
            "file_id": document.file_id,
            "size": document.file_size,
            "title": stem(document.file_name),
            "performer": None,
            "duration": None,
        }
    return None


def image_file_id(message: Message) -> str:
    if message.photo:
        return message.photo[-1].file_id  # eng katta o'lchamdagi nusxa
    return message.document.file_id


def clean_text(text: str | None) -> str:
    """Nom/ijrochi uchun matn: bir qatorga keltiriladi va uzunligi cheklanadi."""
    return re.sub(r"\s+", " ", text or "").strip()[:100]


async def apply_edit(
    message: Message,
    bot: Bot,
    audio: dict,
    *,
    image_id: str | None = None,
    title: str | None = None,
    performer: str | None = None,
    buttons_message_id: int | None = None,
    ask_message_id: int | None = None,
) -> None:
    """Audioni yangi muqova / nom / ijrochi bilan qayta yuboradi. O'zgartirilmagan narsalar saqlanadi.

    Muvaffaqiyatli tugagach eski nusxadagi tugmalar olib tashlanadi (`buttons_message_id`),
    shunda keyingi tahrirlar doim eng yangi nusxa ustida bajariladi, va botning
    "yangi nomini yozing" degan so'rovi o'chiriladi (`ask_message_id`).
    """
    name = "audio: muqova" if image_id else "audio: nom" if title else "audio: ijrochi"
    async with job(message, name) as current:
        if audio["size"] and audio["size"] > TG_DOWNLOAD_LIMIT:
            raise UserError(TOO_BIG_TO_DOWNLOAD)

        await current.step("⏳ Audioni Telegramdan olyapman…", phrases.DOWNLOAD)
        source = current.dir / "audio"
        await bot.download(audio["file_id"], destination=source, timeout=300)
        current.file("audio", source)

        cover = None
        thumb = current.dir / "thumb.jpg"
        if image_id:
            image = current.dir / "image"
            await bot.download(image_id, destination=image, timeout=120)
            current.file("rasm", image)
            await current.step("🖼 Muqova qo'yilmoqda…")
            cover = current.dir / "cover.jpg"
            await ffmpeg.make_cover(image, cover, thumb)
        else:
            await current.step("✏️ Ma'lumotlar yangilanmoqda…")

        new_title = title or audio["title"] or "Audio"
        new_performer = performer or audio["performer"]
        result = await ffmpeg.retag(source, current.dir / "result", cover=cover, title=new_title, artist=new_performer)
        # Rasm o'zgarmagan bo'lsa, fayl ichidagi eski muqovadan kichik nusxa olamiz.
        has_thumb = bool(cover) or await ffmpeg.thumb_from_media(result, thumb)
        current.file("chiqish", result)
        current.detail(format=result.suffix, nom=new_title, ijrochi=new_performer, muqova=has_thumb)

        await current.step("📤 Telegramga yuborilmoqda…", phrases.UPLOAD)
        file_name = f"{new_performer} - {new_title}" if new_performer else new_title
        await message.reply_audio(
            FSInputFile(result, filename=safe_filename(file_name) + result.suffix),
            title=new_title,
            performer=new_performer,
            duration=audio["duration"],
            thumbnail=FSInputFile(thumb) if has_thumb else None,
            reply_markup=AUDIO_KB,
        )

        if buttons_message_id:
            with suppress(TelegramAPIError):
                await bot.edit_message_reply_markup(
                    chat_id=message.chat.id, message_id=buttons_message_id, reply_markup=None
                )
        if ask_message_id:
            with suppress(TelegramAPIError):
                await bot.delete_message(chat_id=message.chat.id, message_id=ask_message_id)


@router.message(IS_AUDIO)
async def on_audio(message: Message) -> None:
    await message.reply("🎵 Audio qabul qilindi. Nimasini o'zgartiramiz?", reply_markup=AUDIO_KB)


@router.callback_query(F.data.in_({"cover", "title", "artist"}))
async def on_edit_button(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    prompt = callback.message
    audio = None
    if isinstance(prompt, Message):
        # Tugma bot yuborgan audioning o'zida yoki foydalanuvchi audiosiga javobda turadi.
        audio = audio_source(prompt) or audio_source(prompt.reply_to_message)
    if audio is None:
        await callback.answer("Audio topilmadi. Uni qaytadan yuboring.", show_alert=True)
        return
    if audio["size"] and audio["size"] > TG_DOWNLOAD_LIMIT:
        await callback.answer(TOO_BIG_TO_DOWNLOAD, show_alert=True)
        return

    quote = html_decoration.quote
    if callback.data == "cover":
        next_state, text = Edit.waiting_photo, "🖼 Endi muqova uchun rasm yuboring."
    elif callback.data == "title":
        next_state = Edit.waiting_title
        text = f"✏️ Yangi nomini yozib yuboring.\nHozirgi nomi: <b>{quote(audio['title'] or '—')}</b>"
    else:
        next_state = Edit.waiting_artist
        text = f"👤 Ijrochining yangi nomini yozib yuboring.\nHozirgi ijrochi: <b>{quote(audio['performer'] or '—')}</b>"

    # Oldingi javobsiz qolgan so'rov bo'lsa, chalkashmasligi uchun o'chiramiz.
    previous_ask = (await state.get_data()).get("ask_id")
    if previous_ask:
        with suppress(TelegramAPIError):
            await bot.delete_message(chat_id=prompt.chat.id, message_id=previous_ask)

    await callback.answer()
    ask = await prompt.reply(f"{text}\n\nBekor qilish: /cancel")
    await state.set_state(next_state)
    await state.set_data({"audio": audio, "buttons_id": prompt.message_id, "ask_id": ask.message_id})


async def _pending(message: Message, state: FSMContext) -> dict | None:
    """Kutilayotgan tahrir ma'lumotlarini oladi va holatni tozalaydi."""
    data = await state.get_data()
    await state.clear()
    if not data.get("audio"):
        await message.reply("Audio topilmadi. Uni qaytadan yuboring.")
        return None
    return data


@router.message(IS_IMAGE, F.reply_to_message.func(lambda replied: audio_source(replied) is not None))
async def on_image_reply_to_audio(message: Message, bot: Bot, state: FSMContext) -> None:
    """Rasm audioga javob (reply) qilib yuborilgan — tugmasiz ham ishlaydi."""
    await state.clear()
    replied = message.reply_to_message
    await apply_edit(
        message, bot, audio_source(replied),
        image_id=image_file_id(message),
        buttons_message_id=replied.message_id if replied.reply_markup else None,
    )


@router.message(StateFilter(Edit), IS_IMAGE)
async def on_cover_image(message: Message, bot: Bot, state: FSMContext) -> None:
    """Tahrir kutilayotganda rasm keldi: qaysi tugma bosilgan bo'lsa ham, rasm — muqova degani."""
    if data := await _pending(message, state):
        await apply_edit(
            message, bot, data["audio"],
            image_id=image_file_id(message),
            buttons_message_id=data.get("buttons_id"),
            ask_message_id=data.get("ask_id"),
        )


@router.message(Edit.waiting_title, IS_PLAIN_TEXT)
async def on_new_title(message: Message, bot: Bot, state: FSMContext) -> None:
    title = clean_text(message.text)
    if not title:
        await message.reply("Nom bo'sh bo'lmasligi kerak. Qaytadan yozing yoki /cancel bosing.")
        return
    if data := await _pending(message, state):
        await apply_edit(
            message, bot, data["audio"], title=title,
            buttons_message_id=data.get("buttons_id"), ask_message_id=data.get("ask_id"),
        )


@router.message(Edit.waiting_artist, IS_PLAIN_TEXT)
async def on_new_artist(message: Message, bot: Bot, state: FSMContext) -> None:
    performer = clean_text(message.text)
    if not performer:
        await message.reply("Ijrochi nomi bo'sh bo'lmasligi kerak. Qaytadan yozing yoki /cancel bosing.")
        return
    if data := await _pending(message, state):
        await apply_edit(
            message, bot, data["audio"], performer=performer,
            buttons_message_id=data.get("buttons_id"), ask_message_id=data.get("ask_id"),
        )


@router.message(IS_IMAGE)
async def on_stray_image(message: Message) -> None:
    await message.reply(
        "🖼 Rasmni musiqaga muqova qilish uchun avval audio yuboring "
        "va «Muqova rasmi» tugmasini bosing."
    )
