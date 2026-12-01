"""Resurs monitori: bot va u ishga tushirgan dasturlar (ffmpeg, node/deno) xotirasi hamda CPU."""

import asyncio
import logging
import shutil
import tempfile
import time
from dataclasses import dataclass, field

import psutil

log = logging.getLogger("bot.resurs")

MB = 1024 * 1024
SAMPLE_BUSY = 1.0  # ish paytida o'lchash oralig'i (cho'qqini ushlash uchun tez-tez)
SAMPLE_IDLE = 5.0
LOG_BUSY = 5.0  # ish paytida logga yozish oralig'i
LOG_IDLE = 60.0


@dataclass(slots=True)
class Snapshot:
    bot_mb: int
    children_mb: int
    cpu_seconds: float
    children: list[str] = field(default_factory=list)

    @property
    def total_mb(self) -> int:
        return self.bot_mb + self.children_mb

    def describe(self) -> str:
        """Xotira nimadan iborat: "bot=235MB, node.exe=95MB ffmpeg.exe=146MB"."""
        if not self.children:
            return f"bot={self.bot_mb}MB"
        return f"bot={self.bot_mb}MB, bolalar={self.children_mb}MB: {' '.join(self.children)}"


@dataclass(slots=True)
class JobStats:
    peak_mb: int = 0
    peak_detail: str = ""

    def update(self, snap: Snapshot) -> None:
        if snap.total_mb > self.peak_mb:
            self.peak_mb = snap.total_mb
            self.peak_detail = snap.describe()


# Hozir bajarilayotgan ishlar: ish raqami -> statistikasi.
ACTIVE: dict[int, JobStats] = {}


def track(job_id: int) -> JobStats:
    stats = JobStats()
    stats.update(snapshot())
    ACTIVE[job_id] = stats
    return stats


def untrack(job_id: int) -> None:
    ACTIVE.pop(job_id, None)


def snapshot() -> Snapshot:
    me = psutil.Process()
    times = me.cpu_times()
    snap = Snapshot(bot_mb=me.memory_info().rss // MB, children_mb=0, cpu_seconds=times.user + times.system)
    for child in me.children(recursive=True):
        try:
            with child.oneshot():
                rss = child.memory_info().rss // MB
                child_times = child.cpu_times()
                name = child.name()
        except psutil.Error:
            continue  # jarayon o'lchash paytida tugab qoldi
        snap.children_mb += rss
        snap.cpu_seconds += child_times.user + child_times.system
        snap.children.append(f"{name}={rss}MB")
    return snap


def _report(snap: Snapshot, cpu_percent: float) -> None:
    try:
        free_gb = shutil.disk_usage(tempfile.gettempdir()).free / 2**30
    except OSError:
        free_gb = -1
    log.info(
        "RESURS | jami=%dMB (%s) | CPU=%.0f%% | faol ishlar=%d | tizim RAM=%.0f%% | tmp bo'sh=%.1fGB",
        snap.total_mb, snap.describe(), cpu_percent, len(ACTIVE),
        psutil.virtual_memory().percent, free_gb,
    )


async def run_monitor() -> None:
    """Fon vazifasi. Har bir log qatori — o'tgan oraliqdagi ENG YUQORI xotira va CPU.

    CPU foizi bitta yadroga nisbatan: 200% = ikki yadro to'liq band.
    """
    previous = await asyncio.to_thread(snapshot)
    previous_at = time.monotonic()
    _report(previous, 0.0)
    last_log = previous_at
    window_cpu = 0.0
    window_peak: Snapshot | None = None

    while True:
        await asyncio.sleep(SAMPLE_BUSY if ACTIVE else SAMPLE_IDLE)
        try:
            snap = await asyncio.to_thread(snapshot)
        except psutil.Error as exc:
            log.warning("Resursni o'lchab bo'lmadi: %s", exc)
            continue
        now = time.monotonic()
        # Bola jarayon tugasa uning vaqti yig'indidan chiqib ketadi — manfiy bo'lib qolmasin.
        cpu = max(0.0, snap.cpu_seconds - previous.cpu_seconds) / max(now - previous_at, 1e-6) * 100
        window_cpu = max(window_cpu, cpu)
        if window_peak is None or snap.total_mb > window_peak.total_mb:
            window_peak = snap
        previous, previous_at = snap, now

        for stats in ACTIVE.values():
            stats.update(snap)

        if now - last_log >= (LOG_BUSY if ACTIVE else LOG_IDLE):
            _report(window_peak, window_cpu)
            last_log, window_cpu, window_peak = now, 0.0, None
