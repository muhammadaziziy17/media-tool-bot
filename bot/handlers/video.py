"""Video -> audio va video -> dumaloq video (krujok)."""

from dataclasses import dataclass

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, FSInputFile, Message

from .. import ffmpeg, phrases
from ..config import TG_DOWNLOAD_LIMIT
from .common import AUDIO_KB, TOO_BIG_TO_DOWNLOAD, VIDEO_KB, job, safe_filename, stem

router = Router(name="video")


@dataclass(slots=True)
class VideoSource:
    file_id: str
    size: int | None
    name: str | None


def video_source(message: Message | None) -> VideoSource | None:
    if message is None:
        return None
    if message.video:
        return VideoSource(message.video.file_id, message.video.file_size, message.video.file_name)
    if message.video_note:
        return VideoSource(message.video_note.file_id, message.video_note.file_size, None)
    if message.animation:
        return VideoSource(message.animation.file_id, message.animation.file_size, message.animation.file_name)
    document = message.document
    if document and (document.mime_type or "").startswith("video/"):
        return VideoSource(document.file_id, document.file_size, document.file_name)
    return None


@router.message(F.video | F.video_note | F.animation | F.document.mime_type.startswith("video/"))
async def on_video(message: Message) -> None:
    await message.reply("🎬 Video qabul qilindi. Nima qilamiz?", reply_markup=VIDEO_KB)


@router.callback_query(F.data.in_({"v2a", "v2n"}))
async def on_video_action(callback: CallbackQuery, bot: Bot) -> None:
    prompt = callback.message
    origin = prompt.reply_to_message if isinstance(prompt, Message) else None
    source = video_source(origin)
    if origin is None or source is None:
        await callback.answer("Video topilmadi. Uni qaytadan yuboring.", show_alert=True)
        return
    if source.size and source.size > TG_DOWNLOAD_LIMIT:
        await callback.answer(TOO_BIG_TO_DOWNLOAD, show_alert=True)
        return
    await callback.answer()

    name = "video->audio" if callback.data == "v2a" else "video->krujok"
    async with job(origin, name) as current:
        await current.step("⏳ Videongizni Telegramdan olyapman…", phrases.DOWNLOAD)
        video = current.dir / "input"
        await bot.download(source.file_id, destination=video, timeout=300)
        current.file("kirish", video)

        if callback.data == "v2a":
            await current.step("🎧 Audio ajratilmoqda…")
            audio = current.dir / "audio.mp3"
            duration = await ffmpeg.extract_audio(video, audio)
            title = stem(source.name) or "Audio"
            current.file("chiqish", audio)
            current.detail(davomiylik=f"{duration}s")
            await current.step("📤 Telegramga yuborilmoqda…", phrases.UPLOAD)
            await origin.reply_audio(
                FSInputFile(audio, filename=f"{safe_filename(title)}.mp3"),
                title=title,
                duration=duration or None,
                reply_markup=AUDIO_KB,
            )
        else:
            await current.step("⚪ Dumaloq video tayyorlanmoqda…")
            note = current.dir / "note.mp4"
            duration, trimmed = await ffmpeg.make_video_note(video, note)
            current.file("chiqish", note)
            current.detail(davomiylik=f"{duration}s", qisqartirildi=trimmed)
            await current.step("📤 Telegramga yuborilmoqda…", phrases.UPLOAD)
            await origin.reply_video_note(
                FSInputFile(note),
                duration=duration or None,
                length=ffmpeg.NOTE_SIZE,
            )
            if trimmed:
                await origin.reply(
                    f"ℹ️ Dumaloq video {ffmpeg.NOTE_MAX_SECONDS} soniyadan oshmaydi, "
                    "shuning uchun videoning boshidagi qismi olindi."
                )
