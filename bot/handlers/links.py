"""YouTube / Instagram / TikTok havolalari: video yoki audio ko'rinishida yuklash."""

import asyncio

from aiogram import F, Router
from aiogram.types import CallbackQuery, FSInputFile, Message
from aiogram.utils.text_decorations import html_decoration

from .. import ffmpeg, phrases
from ..downloader import download_audio, download_video, find_url
from .common import AUDIO_KB, LINK_KB, job, safe_filename

router = Router(name="links")


@router.message(F.text)
async def on_text(message: Message) -> None:
    if not find_url(message.text):
        await message.reply(
            "Menga video, audio yoki YouTube / Instagram / TikTok havolasini yuboring.\n"
            "To'liq yo'riqnoma: /help"
        )
        return
    await message.reply("🔗 Havola qabul qilindi. Qaysi ko'rinishda yuklaymiz?", reply_markup=LINK_KB)


@router.callback_query(F.data.in_({"dl:v", "dl:a"}))
async def on_download(callback: CallbackQuery) -> None:
    prompt = callback.message
    origin = prompt.reply_to_message if isinstance(prompt, Message) else None
    url = find_url(origin.text or origin.caption) if origin else None
    if origin is None or url is None:
        await callback.answer("Havola topilmadi. Uni qaytadan yuboring.", show_alert=True)
        return
    await callback.answer()

    name = "havola->audio" if callback.data == "dl:a" else "havola->video"
    async with job(origin, name) as current:
        current.detail(url=url)
        await current.step("⏳ Yuklab olinmoqda…", phrases.DOWNLOAD)

        # Yuklash alohida oqimda ishlaydi; foiz va bosqich xabarlarini voqealar sikliga uzatamiz.
        loop = asyncio.get_running_loop()

        def report(kind: str, done: float, total: float | None) -> None:
            loop.call_soon_threadsafe(current.on_progress, kind, done, total)

        if callback.data == "dl:a":
            media = await download_audio(url, current.dir, report)
            thumb = current.dir / "thumb.jpg"
            has_thumb = await ffmpeg.thumb_from_media(media.path, thumb)
            current.file("chiqish", media.path)
            current.detail(davomiylik=f"{media.duration}s", muqova=has_thumb)
            await current.step("📤 Telegramga yuborilmoqda…", phrases.UPLOAD)
            await origin.reply_audio(
                FSInputFile(media.path, filename=f"{safe_filename(media.title)}.mp3"),
                title=media.title[:120],
                performer=media.uploader,
                duration=media.duration,
                thumbnail=FSInputFile(thumb) if has_thumb else None,
                reply_markup=AUDIO_KB,
            )
        else:
            media = await download_video(url, current.dir, report)
            current.file("chiqish", media.path)
            current.detail(davomiylik=f"{media.duration}s", olcham=f"{media.width}x{media.height}")
            await current.step("📤 Telegramga yuborilmoqda…", phrases.UPLOAD)
            await origin.reply_video(
                FSInputFile(media.path, filename=f"{safe_filename(media.title)}.mp4"),
                caption=html_decoration.quote(media.title[:900]),
                duration=media.duration,
                width=media.width,
                height=media.height,
                supports_streaming=True,
            )
        if media.note:
            # Sifat nega pasaytirilganini tushuntiramiz.
            current.detail(izoh=media.note)
            await origin.reply(media.note)
