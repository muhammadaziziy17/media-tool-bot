from contextlib import suppress

from aiogram import Bot, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

router = Router(name="start")

HELP = (
    "👋 Salom! Men media botman. Nimalar qila olaman:\n\n"
    "🎬 <b>Video yuboring</b> — undan audio ajratib beraman yoki dumaloq video (krujok) qilib beraman.\n\n"
    "🎵 <b>Audio yuboring</b> — muqova rasmini, nomini va ijrochisini o'zgartirib beraman. "
    "Videodan ajratilgan yoki havoladan yuklangan audioga ham shunday qilish mumkin.\n\n"
    "🔗 <b>YouTube, Instagram yoki TikTok havolasini yuboring</b> — video yoki audio ko'rinishida yuklab beraman.\n\n"
    "<i>Cheklovlar (Telegram qoidasi): menga yuboriladigan fayl 20 MB gacha, "
    "men yuboradigan fayl 50 MB gacha. Dumaloq video 1 daqiqagacha.</i>\n\n"
    "🥲 Men serverda <b>«Kaaambaaag'aaal»</b> tarifda ishlayman. "
    "Qandaydir kechikishlar bo'lsa, oldindan uzr so'rayman 🙏"
)


@router.message(CommandStart())
@router.message(Command("help"))
async def on_start(message: Message) -> None:
    await message.answer(HELP)


@router.message(Command("cancel"))
async def on_cancel(message: Message, state: FSMContext, bot: Bot) -> None:
    if await state.get_state() is None:
        await message.answer("Bekor qiladigan narsa yo'q.")
        return
    # Botning javobsiz qolgan so'rovini ("yangi nomini yozing…") ham olib tashlaymiz.
    ask_id = (await state.get_data()).get("ask_id")
    if ask_id:
        with suppress(TelegramAPIError):
            await bot.delete_message(chat_id=message.chat.id, message_id=ask_id)
    await state.clear()
    await message.answer("Bekor qilindi.")
