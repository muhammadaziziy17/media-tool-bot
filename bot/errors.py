class UserError(Exception):
    """Matni foydalanuvchiga to'g'ridan-to'g'ri ko'rsatiladigan xato."""


class NoAudioError(UserError):
    def __init__(self) -> None:
        super().__init__("🔇 Bu faylda ovoz yo'q.")


class FFmpegError(RuntimeError):
    """ffmpeg/ffprobe xato bilan tugadi (texnik xato, logga yoziladi)."""
