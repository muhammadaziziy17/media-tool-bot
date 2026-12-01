"""ffmpeg ustidagi yupqa qatlam: audio ajratish, dumaloq video, muqova va teglar."""

import asyncio
import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path

from .errors import FFmpegError, NoAudioError, UserError

NOTE_SIZE = 384  # dumaloq video tomoni (piksel)
NOTE_MAX_SECONDS = 60  # Telegram dumaloq videoni 1 daqiqa bilan cheklaydi

# Video kodlashda oqimlar soni. Kam oqim — kam xotira (kichik server uchun muhim).
THREADS = os.getenv("FFMPEG_THREADS", "").strip() or "2"

_SQUARE = "crop='min(iw,ih)':'min(iw,ih)'"


@dataclass(slots=True)
class MediaInfo:
    duration: int | None
    width: int | None
    height: int | None

log = logging.getLogger(__name__)


def _short(args: tuple[object, ...]) -> str:
    """Logda o'qish oson bo'lishi uchun to'liq yo'llar o'rniga fayl nomlari."""
    return " ".join(arg.name if isinstance(arg, Path) else str(arg) for arg in args)


async def _run(program: str, *args: object) -> bytes:
    started = time.perf_counter()
    try:
        proc = await asyncio.create_subprocess_exec(
            program,
            *map(str, args),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as exc:
        raise FFmpegError(f"{program} topilmadi — ffmpeg o'rnatilganmi?") from exc
    out, err = await proc.communicate()
    elapsed = time.perf_counter() - started
    level = logging.INFO if program == "ffmpeg" else logging.DEBUG
    if proc.returncode != 0:
        message = err.decode(errors="replace").strip()
        log.error("%s XATO rc=%s | %.2fs | %s\n%s", program, proc.returncode, elapsed, _short(args), message[-2000:])
        raise FFmpegError(message[-800:])
    log.log(level, "%s ok | %.2fs | %s", program, elapsed, _short(args))
    return out


async def _ffmpeg(*args: object) -> None:
    await _run("ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *args)


async def _probe(path: Path) -> dict:
    out = await _run(
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", path,
    )
    return json.loads(out)


def _stream(info: dict, kind: str) -> dict | None:
    for stream in info.get("streams", []):
        if stream.get("codec_type") != kind:
            continue
        # Audio fayl ichidagi muqova rasmi ham "video" oqimi bo'lib ko'rinadi.
        if kind == "video" and stream.get("disposition", {}).get("attached_pic"):
            continue
        return stream
    return None


def _duration(info: dict) -> int:
    try:
        return round(float(info["format"]["duration"]))
    except (KeyError, TypeError, ValueError):
        return 0


async def media_info(path: Path) -> MediaInfo:
    """Faylning haqiqiy davomiyligi va o'lchami."""
    info = await _probe(path)
    video = _stream(info, "video") or {}
    return MediaInfo(_duration(info) or None, video.get("width"), video.get("height"))


async def extract_audio(src: Path, dst: Path) -> int:
    """Videodan MP3 ajratadi. Davomiylikni (soniya) qaytaradi."""
    info = await _probe(src)
    if not _stream(info, "audio"):
        raise NoAudioError()
    await _ffmpeg("-i", src, "-vn", "-map", "0:a:0", "-c:a", "libmp3lame", "-b:a", "192k", dst)
    return _duration(info)


async def make_video_note(src: Path, dst: Path) -> tuple[int, bool]:
    """Videoni kvadrat qilib qirqadi va dumaloq video formatiga o'tkazadi.

    (davomiylik, qisqartirildimi) juftligini qaytaradi.
    """
    info = await _probe(src)
    if not _stream(info, "video"):
        raise UserError("🎬 Bu faylda video tasvir yo'q.")
    await _ffmpeg(
        "-threads", THREADS,
        "-i", src,
        "-t", NOTE_MAX_SECONDS,
        "-vf", f"{_SQUARE},scale={NOTE_SIZE}:{NOTE_SIZE},setsar=1,format=yuv420p",
        "-filter_threads", THREADS,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
        "-maxrate", "1200k", "-bufsize", "2400k",
        "-threads", THREADS,
        "-c:a", "aac", "-b:a", "64k", "-ac", "1",
        "-movflags", "+faststart",
        dst,
    )
    source_duration = _duration(info)
    trimmed = source_duration > NOTE_MAX_SECONDS
    return min(source_duration, NOTE_MAX_SECONDS), trimmed


async def make_cover(image: Path, cover: Path, thumb: Path) -> None:
    """Rasmdan kvadrat muqova (faylga joylash uchun) va Telegram uchun kichik nusxa yasaydi."""
    await _ffmpeg(
        "-i", image, "-vf", f"{_SQUARE},scale=800:800",
        "-frames:v", "1", "-pix_fmt", "yuvj420p", "-q:v", "3", cover,
    )
    await _ffmpeg("-i", cover, "-vf", "scale=320:320", "-frames:v", "1", "-q:v", "4", thumb)


async def retag(
    audio: Path,
    dst_stem: Path,
    *,
    cover: Path | None = None,
    title: str | None = None,
    artist: str | None = None,
) -> Path:
    """Audio faylning muqovasi, nomi va ijrochisini yangilaydi. Tayyor fayl yo'lini qaytaradi.

    `cover` berilmasa fayldagi mavjud muqova saqlanadi. MP3 va AAC qayta kodlanmaydi
    (sifat yo'qolmaydi), boshqa formatlar MP3 ga o'tkaziladi.
    """
    info = await _probe(audio)
    stream = _stream(info, "audio")
    if not stream:
        raise NoAudioError()
    codec = stream.get("codec_name")
    has_picture = any(s.get("codec_type") == "video" for s in info.get("streams", []))

    args: list[object] = ["-i", audio]
    if cover:
        args += ["-i", cover, "-map", "0:a:0", "-map", "1:v:0", "-c:v", "copy"]
    elif has_picture:
        args += ["-map", "0:a:0", "-map", "0:v:0", "-c:v", "copy"]
    else:
        args += ["-map", "0:a:0"]
    picture = bool(cover) or has_picture

    if title:
        args += ["-metadata", f"title={title}"]
    if artist:
        args += ["-metadata", f"artist={artist}"]

    if codec in {"aac", "alac"}:
        dst = dst_stem.with_suffix(".m4a")
        args += ["-c:a", "copy"]
        if picture:
            args += ["-disposition:v:0", "attached_pic"]
    else:
        dst = dst_stem.with_suffix(".mp3")
        args += ["-c:a", "copy"] if codec == "mp3" else ["-c:a", "libmp3lame", "-b:a", "192k"]
        args += ["-id3v2_version", "3"]
        if picture:
            args += ["-metadata:s:v", "title=Album cover", "-metadata:s:v", "comment=Cover (front)"]
    await _ffmpeg(*args, dst)
    return dst


async def thumb_from_media(src: Path, thumb: Path) -> bool:
    """Fayl ichidagi muqovadan (yoki birinchi kadrdan) Telegram uchun kichik rasm oladi."""
    info = await _probe(src)
    if not any(stream.get("codec_type") == "video" for stream in info.get("streams", [])):
        return False  # muqovasi yo'q audio — bu xato emas
    try:
        await _ffmpeg(
            "-i", src, "-an", "-map", "0:v:0",
            "-vf", f"{_SQUARE},scale=320:320",
            "-frames:v", "1", "-pix_fmt", "yuvj420p", "-q:v", "4", thumb,
        )
    except FFmpegError:
        return False
    return thumb.exists()
