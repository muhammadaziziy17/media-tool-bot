"""Handlerlar uchun umumiy narsalar: tugmalar, navbat, jonli holat xabari, xatolar va log."""

import asyncio
import itertools
import logging
import random
import re
import tempfile
import time
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncIterator, Sequence

from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from .. import monitor, phrases
from ..config import MAX_JOBS, TG_DOWNLOAD_LIMIT
from ..errors import FFmpegError, UserError

log = logging.getLogger(__name__)

_slots = asyncio.Semaphore(MAX_JOBS)
_job_ids = itertools.count(1)
_waiting: list[int] = []  # navbatda turgan ishlar (kelish tartibida)

# Holat xabari shuncha soniyada bir yangilanadi (Telegram cheklovidan ancha past).
# Chiqadigan gaplarning o'zi bot/phrases.py faylida.
TICK_SECONDS = 4.0

# Yuklab oluvchi (downloader) xabar beradigan bosqichlar: nomi -> (holat matni, gaplar ro'yxati).
STAGES = {
    "convert": ("🎧 MP3 ga o'tkazilmoqda…", phrases.CONVERT),
    "merge": ("🎞 Video va ovoz birlashtirilmoqda…", phrases.CONVERT),
}


def _button(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


VIDEO_KB = InlineKeyboardMarkup(inline_keyboard=[[
    _button("🎵 Audio qilish", "v2a"),
    _button("⚪ Dumaloq video", "v2n"),
]])
AUDIO_KB = InlineKeyboardMarkup(inline_keyboard=[
    [_button("🖼 Muqova rasmi", "cover")],
    [_button("✏️ Nomi", "title"), _button("👤 Ijrochi", "artist")],
])
LINK_KB = InlineKeyboardMarkup(inline_keyboard=[[
    _button("🎬 Video", "dl:v"),
    _button("🎵 Audio", "dl:a"),
]])

TOO_BIG_TO_DOWNLOAD = (
    f"📦 Fayl {TG_DOWNLOAD_LIMIT // (1024 * 1024)} MB dan katta. "
    "Telegram botlarga bundan katta faylni yuklab olishga ruxsat bermaydi."
)


def safe_filename(name: str | None, fallback: str = "media") -> str:
    """Fayl nomi uchun yaroqsiz belgilarni olib tashlaydi."""
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", name or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned[:80] or fallback


def stem(file_name: str | None) -> str | None:
    """Fayl nomining kengaytmasiz qismi: "qoshiq.mp4" -> "qoshiq"."""
    return Path(file_name).stem if file_name else None


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


@dataclass(slots=True)
class Job:
    id: int
    name: str
    status: Message
    dir: Path = field(default_factory=Path)
    details: dict[str, str] = field(default_factory=dict)
    stage: str = ""
    progress: str = ""  # bosqich ostidagi qator, masalan "📥 12.3 / 29.5 MB (41%)"
    queued: bool = True
    closed: bool = False
    started: float = field(default_factory=time.perf_counter)
    _step_at: float = field(default_factory=time.perf_counter)
    _ticks: int = 0
    _shown: str = ""
    _lines: list[str] = field(default_factory=list)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    _background: set = field(default_factory=set)

    def _shuffle(self, lines: Sequence[str]) -> None:
        self._lines = random.sample(list(lines), len(lines))

    def _queue_text(self) -> str:
        position = _waiting.index(self.id) + 1 if self.id in _waiting else 1
        return f"🧍 Navbatdasiz — o'rningiz: {position}"

    def _text(self) -> str:
        head = self._queue_text() if self.queued else self.stage
        if self.progress and not self.queued:
            head = f"{head}\n{self.progress}"
        if self._ticks == 0 or not self._lines:
            return head
        phrase = self._lines[(self._ticks - 1) % len(self._lines)]
        return f"{head}\n\n<i>{phrase}</i>\n⏱ {_clock(time.perf_counter() - self.started)}"

    async def _render(self) -> None:
        # Qulf: eski matn yangi matndan keyin yetib borib, uni bosib ketmasligi uchun.
        async with self._lock:
            if self.closed:
                return
            text = self._text()
            if text == self._shown:
                return
            self._shown = text
            with suppress(TelegramAPIError):
                await self.status.edit_text(text)

    async def ticker(self) -> None:
        """Ish cho'zilsa holat xabarini jonli ushlab turadi: gap, vaqt, foiz va navbat o'rni yangilanadi."""
        while True:
            await asyncio.sleep(TICK_SECONDS)
            self._ticks += 1
            await self._render()

    def close_step(self) -> None:
        now = time.perf_counter()
        log.info("ISH #%d | qadam tugadi: %s | %.2fs",
                 self.id, "navbat" if self.queued else self.stage, now - self._step_at)
        self._step_at = now

    async def step(self, text: str, lines: Sequence[str] = phrases.CONVERT) -> None:
        """Yangi bosqich: holat xabari yangilanadi, oldingi bosqich vaqti logga yoziladi.

        `lines` — shu bosqich cho'zilsa ko'rsatiladigan gaplar (bot/phrases.py).
        """
        if self.closed or text == self.stage:
            return
        self.close_step()
        self.stage = text
        self.progress = ""
        self.queued = False
        self._ticks = 0
        self._shuffle(lines)
        await self._render()

    def on_progress(self, kind: str, done: float, total: float | None) -> None:
        """Yuklab oluvchidan kelgan xabar (voqealar siklida chaqiriladi)."""
        if self.closed:
            return
        if kind == "download":
            done_mb = done / 1048576
            if total and total >= done:
                percent = min(99, round(done / total * 100))
                self.progress = f"📥 {done_mb:.1f} / {total / 1048576:.1f} MB ({percent}%)"
            else:
                self.progress = f"📥 {done_mb:.1f} MB yuklandi"
        elif kind in STAGES:
            task = asyncio.ensure_future(self.step(*STAGES[kind]))
            self._background.add(task)
            task.add_done_callback(self._background.discard)

    async def finish(self, text: str) -> None:
        """Yakuniy (xato) xabar. Bu paytda ticker allaqachon to'xtatilgan bo'ladi."""
        async with self._lock:
            with suppress(TelegramAPIError):
                await self.status.edit_text(text)

    def detail(self, **values: object) -> None:
        """Yakuniy log qatoriga qo'shiladigan ma'lumot."""
        self.details.update({key: str(value) for key, value in values.items()})

    def file(self, label: str, path: Path) -> None:
        """Fayl hajmini yakuniy log qatoriga qo'shadi."""
        with suppress(OSError):
            self.detail(**{label: f"{path.stat().st_size / 1048576:.2f}MB"})


@asynccontextmanager
async def job(origin: Message, name: str) -> AsyncIterator[Job]:
    """Og'ir ishni o'raydi: holat xabari, navbat, vaqtinchalik papka, xatolar va log.

    Ish muvaffaqiyatli tugasa holat xabari o'chiriladi, aks holda xato matni
    bilan almashtiriladi. Xatolar tashqariga chiqmaydi.
    """
    user = origin.from_user.id if origin.from_user else "?"
    job_id = next(_job_ids)
    _waiting.append(job_id)
    must_wait = _slots.locked()
    first_text = f"🧍 Navbatdasiz — o'rningiz: {len(_waiting)}" if must_wait else "⏳ Boshlayapman…"
    try:
        status = await origin.reply(first_text)
    except BaseException:
        _waiting.remove(job_id)
        raise
    current = Job(id=job_id, name=name, status=status, _shown=first_text)
    current._shuffle(phrases.QUEUE)
    ticker = asyncio.create_task(current.ticker(), name=f"ish-{job_id}-holat")

    waited = 0.0
    stats = None
    outcome = "ok"
    log.info("ISH #%d boshlandi | %s | user=%s | faol ishlar=%d | navbatda=%d",
             job_id, name, user, len(monitor.ACTIVE), len(_waiting) - 1 if must_wait else 0)
    try:
        try:
            async with _slots:
                _waiting.remove(job_id)
                waited = time.perf_counter() - current.started
                if must_wait:
                    current.close_step()  # navbatda o'tgan vaqt
                current.queued = False
                current.stage = "⏳ Boshlayapman…"
                stats = monitor.track(job_id)
                with tempfile.TemporaryDirectory(prefix="mediabot-", ignore_cleanup_errors=True) as tmp:
                    current.dir = Path(tmp)
                    yield current
        finally:
            if job_id in _waiting:
                _waiting.remove(job_id)
            current.closed = True  # kechikkan yangilanishlar yakuniy xabarni bosib ketmasin
            ticker.cancel()
            with suppress(asyncio.CancelledError):
                await ticker
    except UserError as exc:
        outcome = f"foydalanuvchiga xato ko'rsatildi: {exc}"
        await current.finish(str(exc))
    except FFmpegError as exc:
        outcome = f"FFMPEG XATOSI: {str(exc)[-300:]}"
        await current.finish("❌ Faylni qayta ishlab bo'lmadi. Fayl buzilgan yoki formati noto'g'ri bo'lishi mumkin.")
    except TelegramAPIError as exc:
        outcome = f"TELEGRAM XATOSI: {exc}"
        text = str(exc)
        if "VOICE_MESSAGES_FORBIDDEN" in text:
            message = (
                "🔒 Sizning maxfiylik sozlamalaringiz ovozli va dumaloq video xabarlarni taqiqlaydi. "
                "Sozlamalar → Maxfiylik → Ovozli xabarlar bo'limidan ruxsat bering."
            )
        elif "too big" in text.lower() or "too large" in text.lower():
            message = "📦 Fayl Telegram cheklovidan katta."
        else:
            message = "❌ Telegram faylni qabul qilmadi. Qayta urinib ko'ring."
        await current.finish(message)
    except Exception as exc:
        outcome = f"KUTILMAGAN XATO: {type(exc).__name__}: {exc}"
        log.exception("ISH #%d | kutilmagan xato", job_id)
        await current.finish("❌ Kutilmagan xatolik yuz berdi. Qayta urinib ko'ring.")
    else:
        current.close_step()
        with suppress(TelegramAPIError):
            await current.status.delete()
    finally:
        monitor.untrack(job_id)
        details = " | ".join(f"{key}={value}" for key, value in current.details.items())
        peak = f"{stats.peak_mb}MB ({stats.peak_detail})" if stats else "?"
        log.log(
            logging.INFO if outcome == "ok" or outcome.startswith("foydalanuvchiga") else logging.ERROR,
            "ISH #%d tugadi | %s | user=%s | natija=%s | jami=%.2fs (navbat=%.2fs) | cho'qqi xotira=%s%s",
            job_id, name, user, outcome, time.perf_counter() - current.started, waited,
            peak, f" | {details}" if details else "",
        )
