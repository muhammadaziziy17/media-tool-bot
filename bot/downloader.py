"""YouTube / Instagram / TikTok havolalarini yt-dlp orqali yuklab olish."""

import asyncio
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit, urlunsplit

from yt_dlp import YoutubeDL
from yt_dlp.postprocessor import (
    EmbedThumbnailPP,
    FFmpegExtractAudioPP,
    FFmpegMetadataPP,
    FFmpegThumbnailsConvertorPP,
)
from yt_dlp.utils import DownloadError

from . import ffmpeg
from .config import TG_UPLOAD_LIMIT, YTDLP_COOKIES, YTDLP_PROXY
from .errors import UserError

log = logging.getLogger(__name__)

URL_RE = re.compile(
    r"https?://(?:[\w-]+\.)*(?:youtube\.com|youtu\.be|instagram\.com|tiktok\.com)/[^\s<>]+",
    re.IGNORECASE,
)

LIMIT_MB = TG_UPLOAD_LIMIT // (1024 * 1024)

# Fayl limitga sig'maguncha sifat shu tartibda pasaytiriladi.
VIDEO_TIERS = (1080, 720, 480, 360, 240, 144)
AUDIO_BITRATES = (192, 128, 96, 64)  # kbit/s

# Format tanlanganda yt-dlp info lug'atiga yozib qo'yadigan kalitlar (birlashtirilgan format uchun).
_SELECTION_KEYS = {
    "requested_formats", "requested_downloads", "format", "format_id", "format_note", "ext",
    "protocol", "language", "width", "height", "resolution", "fps", "dynamic_range", "vcodec",
    "vbr", "stretched_ratio", "aspect_ratio", "acodec", "abr", "asr", "audio_channels",
    "filesize", "filesize_approx", "tbr", "url",
}
# Format kalitlari bilan nomi to'qnashsa ham o'chirilmasligi kerak bo'lgan umumiy ma'lumotlar.
_KEEP_KEYS = {
    "id", "title", "duration", "formats", "thumbnails", "thumbnail", "uploader", "channel",
    "extractor", "extractor_key", "webpage_url", "original_url", "_type", "description",
    "subtitles", "automatic_captions", "is_live", "live_status", "track", "artist", "display_id",
}


# Jarayon haqida xabar: (bosqich, yuklangan bayt, jami bayt). Bosqichlar: "download", "convert", "merge".
# Yuklash alohida oqimda (thread) ishlaydi, shuning uchun bu funksiya oqimlar uchun xavfsiz bo'lishi kerak.
Report = Callable[[str, float, float | None], None]


class _Progress:
    """yt-dlp hodisalarini soddalashtirib, sekundiga ko'pi bilan bir marta xabar beradi."""

    def __init__(self, report: Report | None) -> None:
        self.report = report
        self.total: float | None = None
        self._files: dict[str, float] = {}
        self._last = 0.0

    def reset(self, total: float | None) -> None:
        self.total = total
        self._files.clear()

    def on_download(self, event: dict) -> None:
        if not self.report or event.get("status") not in ("downloading", "finished"):
            return
        # Video va ovoz alohida fayl bo'lib yuklanadi — ikkalasining yig'indisini ko'rsatamiz.
        name = str(event.get("filename") or "?")
        self._files[name] = event.get("downloaded_bytes") or event.get("total_bytes") or 0
        now = time.monotonic()
        if event["status"] == "finished" or now - self._last >= 1.0:
            self._last = now
            self.report("download", sum(self._files.values()), self.total)

    def on_postprocess(self, event: dict) -> None:
        if not self.report or event.get("status") != "started":
            return
        stage = {"ExtractAudio": "convert", "Merger": "merge"}.get(str(event.get("postprocessor")))
        if stage:
            self.report(stage, 0, None)


@dataclass(slots=True)
class Media:
    path: Path
    title: str
    uploader: str | None
    duration: int | None
    width: int | None = None
    height: int | None = None
    # Foydalanuvchiga ko'rsatiladigan izoh (masalan, sifat nega pasaytirilgani).
    note: str | None = None


def clean_url(url: str) -> str:
    """TikTok va Instagram havolalaridagi kuzatuv parametrlarini (?_r=..., ?igsh=...) olib tashlaydi."""
    parts = urlsplit(url)
    host = parts.netloc.lower()
    if host.endswith("tiktok.com") or host.endswith("instagram.com"):
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    return url


def find_url(text: str | None) -> str | None:
    match = URL_RE.search(text or "")
    return clean_url(match.group(0)) if match else None


def _options(workdir: Path, progress: _Progress, **extra: object) -> dict:
    options: dict = {
        "progress_hooks": [progress.on_download],
        "postprocessor_hooks": [progress.on_postprocess],
        "outtmpl": {"default": str(workdir / "%(id).60s.%(ext)s")},
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "color": "no_color",  # logga rang kodlari tushmasin
        "logger": logging.getLogger("yt-dlp"),
        "noplaylist": True,
        "playlist_items": "1",
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 20,
        "concurrent_fragment_downloads": 4,
        # YouTube uchun JavaScript muhiti: Docker ichida Deno, kompyuterda Node ham yaraydi.
        "js_runtimes": {"deno": {}, "node": {}},
    }
    if YTDLP_PROXY:
        options["proxy"] = YTDLP_PROXY
    if YTDLP_COOKIES:
        options["cookiefile"] = YTDLP_COOKIES
    options.update(extra)
    return options


def _explain(exc: Exception) -> str:
    text = str(exc).lower()
    if any(s in text for s in ("sign in", "login required", "log in", "cookies", "rate-limit", "rate limit")):
        return (
            "🚫 Sayt bu kontentni login qilmasdan bermayapti (yoki serverni vaqtincha chekladi). "
            "Birozdan so'ng qayta urinib ko'ring."
        )
    if "private" in text:
        return "🔒 Bu kontent yopiq (private)."
    if "no video formats" in text or "no media" in text or "there is no video" in text:
        return "🖼 Bu havolada video topilmadi (rasm bo'lsa kerak)."
    if "unsupported url" in text:
        return "🔗 Bu havola qo'llab-quvvatlanmaydi."
    if "unavailable" in text or "not available" in text or "removed" in text:
        return "🚫 Bu kontent mavjud emas yoki o'chirilgan."
    if any(s in text for s in ("timed out", "connection was reset", "connection reset", "connection refused",
                               "getaddrinfo", "name or service not known", "network is unreachable")):
        return (
            "🌐 Saytga ulana olmadim: men ishlayotgan tarmoqdan bu sayt ochilmayapti "
            "(bloklangan bo'lishi mumkin). Birozdan so'ng qayta urinib ko'ring."
        )
    return "❌ Yuklab bo'lmadi. Havolani tekshirib, qayta urinib ko'ring."


def _extract(ydl: YoutubeDL, url: str) -> dict:
    """Havola haqidagi ma'lumotni oladi (faylni yuklamasdan)."""
    started = time.perf_counter()
    info = ydl.extract_info(url, download=False)
    if info and info.get("entries"):
        info = next((entry for entry in info["entries"] if entry), None)
    if info:
        log.info(
            "yt-dlp ma'lumot | %s | id=%s | %r | davomiylik=%ss | formatlar=%d | %.1fs",
            info.get("extractor"), info.get("id"), str(info.get("title"))[:80], info.get("duration"),
            len(info.get("formats") or []), time.perf_counter() - started,
        )
    if not info:
        raise UserError("🖼 Bu havolada video topilmadi.")
    if info.get("is_live"):
        raise UserError("🔴 Jonli efirni yuklab bo'lmaydi.")
    return info


def _reset_selection(info: dict) -> None:
    """Oldingi format tanlovidan qolgan kalitlarni o'chiradi.

    Busiz yt-dlp yangi tanlov o'rniga eskisini (masalan, oldingi sifatdagi
    video+audio juftligini) yuklab yuborishi va hajm noto'g'ri baholanishi mumkin.
    """
    stale = set(_SELECTION_KEYS)
    for fmt in info.get("formats") or ():
        stale.update(fmt)
    for key in stale - _KEEP_KEYS:
        info.pop(key, None)


def _selected(info: dict) -> tuple[dict, int | None]:
    """Tanlangan video format va umumiy taxminiy hajm (bayt)."""
    by_id = {fmt.get("format_id"): fmt for fmt in info.get("formats") or ()}
    parts = [by_id[i] for i in str(info.get("format_id") or "").split("+") if i in by_id]
    if not parts:
        return info, None
    duration = info.get("duration") or 0
    total: int | None = 0
    for fmt in parts:
        size = fmt.get("filesize") or fmt.get("filesize_approx")
        if not size and fmt.get("tbr") and duration:
            size = fmt["tbr"] * 125 * duration  # kbit/s -> bayt
        total = None if (total is None or not size) else total + int(size)
    video = next((fmt for fmt in parts if fmt.get("vcodec") not in (None, "none")), parts[0])
    return video, total


def _quality(fmt: dict) -> int | None:
    """Sifat belgisi: 1280x720 -> 720, 1080x1920 (vertikal) -> 1080."""
    width, height = fmt.get("width"), fmt.get("height")
    if width and height:
        return min(width, height)
    return height or None


def _result_path(result: dict, workdir: Path, suffix: str) -> Path:
    downloads = result.get("requested_downloads") or []
    if downloads and downloads[0].get("filepath"):
        path = Path(downloads[0]["filepath"])
        if path.exists():
            return path
    candidates = sorted(workdir.glob(f"*{suffix}"), key=lambda p: p.stat().st_size, reverse=True)
    if not candidates:
        raise UserError("❌ Yuklab bo'lmadi. Havolani tekshirib, qayta urinib ko'ring.")
    return candidates[0]


def _media(result: dict, path: Path) -> Media:
    duration = result.get("duration")
    return Media(
        path=path,
        title=str(result.get("track") or result.get("title") or "Media").strip() or "Media",
        uploader=result.get("artist") or result.get("uploader") or result.get("channel"),
        duration=round(duration) if duration else None,
    )


def _too_large(duration: float | None) -> UserError:
    length = f" Video {round(duration / 60)} daqiqalik ekan." if duration and duration >= 120 else ""
    return UserError(
        f"📦 Bu fayl juda katta: eng past sifatda ham {LIMIT_MB} MB ga sig'madi.{length} "
        "Telegram botlarga bundan katta fayl yuborishga ruxsat bermaydi 😔"
    )


def _video_sort(height: int) -> list[str]:
    # Avval H.264 (hamma qurilmada ochiladi), keyin kerakli o'lchamga eng yaqini.
    sort = ["vcodec:h264", f"res:{height}", "acodec:aac"]
    if height <= 144:
        sort.append("+abr")  # oxirgi chora: ovoz sifati ham pasaytiriladi
    return sort


# Eslatma: ma'lumot olish va yuklash bitta YoutubeDL obyektida bajarilishi shart —
# YouTube havolalari shu obyektning sessiyasiga bog'langan, aks holda 403 qaytadi.


def _download_video(url: str, workdir: Path, report: Report | None) -> Media:
    progress = _Progress(report)
    options = _options(
        workdir,
        progress,
        format="bv*+ba/b",
        format_sort=_video_sort(VIDEO_TIERS[0]),
        merge_output_format="mp4",
        postprocessors=[{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
        postprocessor_args={"merger": ["-movflags", "+faststart"]},
    )
    rejected: list[int | None] = []  # limitga sig'magan sifatlar (birinchisi — eng yaxshisi)
    tried: set[str] = set()
    with YoutubeDL(options) as ydl:
        info = _extract(ydl, url)
        duration = info.get("duration")
        for height in VIDEO_TIERS:
            # Sifatni pasaytirib, formatni qaytadan tanlaymiz (tarmoqqa qayta murojaatsiz).
            _reset_selection(info)
            ydl.params["format_sort"] = _video_sort(height)
            info = ydl.process_ie_result(info, download=False)
            format_id = str(info.get("format_id"))
            if format_id in tried:
                continue  # bu pog'onada ham o'sha format chiqdi
            tried.add(format_id)

            video, estimate = _selected(info)
            quality = _quality(video)
            too_big = bool(estimate and estimate > TG_UPLOAD_LIMIT)
            log.info(
                "yt-dlp tanlov | <=%dp | format=%s | %sx%s | vcodec=%s | taxminiy=%s%s",
                height, format_id, video.get("width"), video.get("height"), video.get("vcodec"),
                f"{estimate / 1048576:.1f}MB" if estimate else "noma'lum",
                " | katta, sifat pasaytiriladi" if too_big else "",
            )
            if too_big:
                rejected.append(quality)
                continue

            started = time.perf_counter()
            progress.reset(estimate)
            info = ydl.process_ie_result(info, download=True)
            path = _result_path(info, workdir, ".mp4")
            size = path.stat().st_size
            log.info("yt-dlp yuklandi | video | %s | %.1fMB | %.1fs",
                     path.name, size / 1048576, time.perf_counter() - started)
            if size > TG_UPLOAD_LIMIT:
                log.info("yt-dlp | fayl limitdan katta chiqdi, sifat pasaytiriladi")
                path.unlink(missing_ok=True)
                rejected.append(quality)
                continue

            media = _media(info, path)
            wanted = rejected[0] if rejected else None
            if wanted and quality and wanted > quality:
                media.note = (
                    f"{wanted}p da jo'natishning iloji bo'lmadi — hajmi {LIMIT_MB} MB dan oshib ketdi, "
                    f"shuning uchun videoni {quality}p da jo'natdim 😊"
                )
            return media
    raise _too_large(duration)


def _download_audio(url: str, workdir: Path, report: Report | None) -> Media:
    progress = _Progress(report)
    with YoutubeDL(_options(workdir, progress, format="ba/b", writethumbnail=True)) as ydl:
        info = _extract(ydl, url)
        duration = info.get("duration") or 0
        # kbit/s * 125 = bayt/soniya. Sig'adigan eng yuqori sifat tanlanadi.
        bitrate = next(
            (b for b in AUDIO_BITRATES if duration * b * 125 < TG_UPLOAD_LIMIT * 0.97),
            None,
        )
        if bitrate is None:
            raise _too_large(duration)
        ydl.add_post_processor(FFmpegThumbnailsConvertorPP(ydl, format="jpg"), when="before_dl")
        ydl.add_post_processor(
            FFmpegExtractAudioPP(ydl, preferredcodec="mp3", preferredquality=str(bitrate))
        )
        ydl.add_post_processor(FFmpegMetadataPP(ydl))
        ydl.add_post_processor(EmbedThumbnailPP(ydl))
        log.info("yt-dlp tanlov | audio | format=%s | acodec=%s | mp3 %dk",
                 info.get("format_id"), info.get("acodec"), bitrate)
        started = time.perf_counter()
        progress.reset(_selected(info)[1])
        info = ydl.process_ie_result(info, download=True)
    path = _result_path(info, workdir, ".mp3")
    log.info("yt-dlp yuklandi | audio | %s | %.1fMB | %.1fs (yuklash + mp3 ga o'tkazish)",
             path.name, path.stat().st_size / 1048576, time.perf_counter() - started)
    if path.stat().st_size > TG_UPLOAD_LIMIT:
        raise _too_large(duration)
    media = _media(info, path)
    if bitrate < AUDIO_BITRATES[0]:
        media.note = (
            f"Audio ancha uzun ekan — {LIMIT_MB} MB ga sig'ishi uchun sifatini "
            f"{bitrate} kbit/s ga tushirib jo'natdim 😊"
        )
    return media


async def _run(func, url: str, workdir: Path, report: Report | None) -> Media:
    try:
        media = await asyncio.to_thread(func, url, workdir, report)
    except DownloadError as exc:
        log.warning("yt-dlp xatosi (%s): %s", url, exc)
        raise UserError(_explain(exc)) from exc
    # Ba'zi saytlar (masalan, Instagram) davomiylik va o'lchamni bermaydi — faylning o'zidan olamiz.
    details = await ffmpeg.media_info(media.path)
    media.duration = details.duration or media.duration
    media.width, media.height = details.width, details.height
    return media


async def download_video(url: str, workdir: Path, report: Report | None = None) -> Media:
    return await _run(_download_video, url, workdir, report)


async def download_audio(url: str, workdir: Path, report: Report | None = None) -> Media:
    return await _run(_download_audio, url, workdir, report)
