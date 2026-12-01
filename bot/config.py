"""Sozlamalar. Hammasi muhit o'zgaruvchilaridan (env) o'qiladi."""

import base64
import hashlib
import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

# Loyiha ichidagi bin/ papkasida ffmpeg bo'lsa (Windowsda sinash uchun), shuni ishlatamiz.
# PATH ga qo'shilgani uchun yt-dlp ham uni topadi.
_LOCAL_BIN = Path(__file__).resolve().parent.parent / "bin"
if _LOCAL_BIN.is_dir():
    os.environ["PATH"] = f"{_LOCAL_BIN}{os.pathsep}{os.environ.get('PATH', '')}"


def _allowed_users() -> frozenset[int]:
    """ALLOWED_USERS: vergul yoki bo'sh joy bilan ajratilgan Telegram ID lar."""
    raw = os.getenv("ALLOWED_USERS", "").replace(",", " ").split()
    return frozenset(int(item) for item in raw if item.lstrip("-").isdigit())


# Bo'sh bo'lsa bot hamma uchun ochiq.
ALLOWED_USERS = _allowed_users()
# Ruxsati yo'q foydalanuvchiga ko'rsatiladigan aloqa manzili.
ADMIN_CONTACT = os.getenv("ADMIN_CONTACT", "").strip() or "@ismlvmz"

# Log fayllari papkasi (standart: loyiha ichidagi logs/).
LOG_DIR = Path(os.getenv("LOG_DIR", "").strip() or Path(__file__).resolve().parent.parent / "logs")

# Bir vaqtda nechta og'ir ish (ffmpeg / yuklab olish) bajarilishi mumkin.
# Bepul tarifdagi 256 MB xotira uchun 1-2 dan oshirmang.
MAX_JOBS = max(1, int(os.getenv("MAX_JOBS", "2")))

# Telegram Bot API cheklovlari: bot 20 MB gacha faylni yuklab oladi,
# 50 MB gacha faylni yubora oladi.
TG_DOWNLOAD_LIMIT = 20 * 1024 * 1024
TG_UPLOAD_LIMIT = 49 * 1024 * 1024

PORT = int(os.getenv("PORT", "8080"))
WEBHOOK_PATH = "/webhook"
# Telegram webhook so'rovlarini tekshirish uchun maxfiy kalit (tokendan hosil qilinadi).
WEBHOOK_SECRET = hashlib.sha256(f"webhook:{BOT_TOKEN}".encode()).hexdigest()[:48]

YTDLP_PROXY = os.getenv("YTDLP_PROXY", "").strip() or None


def _webhook_base() -> str | None:
    """Webhook manzili. Railway va Fly.io da avtomatik aniqlanadi.

    Hech biri topilmasa (masalan, o'z kompyuteringizda) bot polling rejimida ishlaydi.
    """
    if os.getenv("USE_POLLING", "").strip().lower() in {"1", "true", "yes"}:
        return None
    explicit = os.getenv("WEBHOOK_URL", "").strip()
    if explicit:
        return explicit.rstrip("/")
    railway = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if railway:
        return f"https://{railway}"
    fly = os.getenv("FLY_APP_NAME", "").strip()
    if fly:
        return f"https://{fly}.fly.dev"
    return None


def _cookies_file() -> str | None:
    """yt-dlp uchun cookies.txt: fayl yo'li yoki base64 ko'rinishidagi env."""
    path = os.getenv("YTDLP_COOKIES_FILE", "").strip()
    if path and Path(path).is_file():
        return path
    encoded = os.getenv("YTDLP_COOKIES_B64", "").strip()
    if encoded:
        target = Path(tempfile.gettempdir()) / "ytdlp-cookies.txt"
        target.write_bytes(base64.b64decode(encoded))
        return str(target)
    return None


WEBHOOK_BASE = _webhook_base()
YTDLP_COOKIES = _cookies_file()
