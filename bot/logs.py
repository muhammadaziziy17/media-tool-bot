"""Log sozlamasi: konsolga qisqa (INFO), faylga to'liq (DEBUG) yoziladi.

Log faylidagi asosiy belgilar (qidirish uchun):
  KIRDI / JAVOB  — foydalanuvchidan kelgan har bir xabar yoki tugma va unga ketgan vaqt
  ISH            — og'ir ish (video->audio, krujok, muqova, havola): qadamlar, vaqt, xotira cho'qqisi
  RESURS         — xotira va CPU o'lchovi (ish paytida har 5 soniyada, bo'sh paytda har daqiqada)
  ffmpeg / yt-dlp — tashqi dasturlarning har bir chaqiruvi va davomiyligi
"""

import logging
import platform
import shutil
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from logging.handlers import RotatingFileHandler

from .config import ALLOWED_USERS, LOG_DIR, MAX_JOBS, WEBHOOK_BASE

LOG_FILE = LOG_DIR / "bot.log"
_FORMAT = "%(asctime)s.%(msecs)03d %(levelname)-7s %(name)s: %(message)s"
_DATE = "%Y-%m-%d %H:%M:%S"

log = logging.getLogger("bot")


def setup_logging() -> None:
    # Konsol kodirovkasi sig'dira olmaydigan belgilar (masalan, video nomidagi emoji) logni buzmasin.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass

    formatter = logging.Formatter(_FORMAT, _DATE)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(formatter)
    root.addHandler(console)

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        file = RotatingFileHandler(LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
    except OSError as exc:
        log.warning("Log faylini ochib bo'lmadi (%s) — faqat konsolga yoziladi", exc)
    else:
        file.setLevel(logging.DEBUG)
        file.setFormatter(formatter)
        root.addHandler(file)

    # Kutubxonalarning mayda-chuyda DEBUG xabarlari faylni to'ldirib yubormasin.
    for noisy in ("aiogram", "aiohttp", "asyncio", "urllib3", "curl_cffi", "charset_normalizer"):
        logging.getLogger(noisy).setLevel(logging.INFO)


def _package(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "yo'q"


def _tool_version(program: str) -> str:
    path = shutil.which(program)
    if not path:
        return "TOPILMADI"
    try:
        out = subprocess.run([path, "-version" if program.startswith("ff") else "--version"],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        return f"{path} (ishga tushmadi: {exc})"
    first_line = out.strip().splitlines()[0] if out.strip() else "?"
    return f"{first_line[:60]} [{path}]"


def log_environment() -> None:
    """Ishga tushganda muhit haqida ma'lumot — xatoni tahlil qilishda kerak bo'ladi."""
    import psutil

    memory = psutil.virtual_memory()
    log.info("=" * 70)
    log.info("Bot ishga tushmoqda | rejim=%s | MAX_JOBS=%d | ruxsat berilganlar=%s",
             "webhook" if WEBHOOK_BASE else "polling", MAX_JOBS, len(ALLOWED_USERS) or "hamma")
    log.info("Tizim: %s | Python %s | CPU=%d ta | RAM=%.1f GB (bo'sh %.1f GB)",
             platform.platform(), platform.python_version(), psutil.cpu_count() or 0,
             memory.total / 2**30, memory.available / 2**30)
    log.info("Kutubxonalar: aiogram=%s | yt-dlp=%s | yt-dlp-ejs=%s | curl_cffi=%s",
             _package("aiogram"), _package("yt-dlp"), _package("yt-dlp-ejs"), _package("curl_cffi"))
    log.info("ffmpeg: %s", _tool_version("ffmpeg"))
    log.info("ffprobe: %s", _tool_version("ffprobe"))
    log.info("JS muhiti (YouTube uchun): deno=%s | node=%s", _tool_version("deno"), _tool_version("node"))
    log.info("Log fayli: %s", LOG_FILE)
