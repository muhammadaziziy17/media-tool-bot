"""Ish cho'zilganda holat xabari ostida chiqadigan gaplar.

Bu ro'yxatlarni bemalol o'zgartiring: yangi qator qo'shing, yoqmaganini o'chiring.
Har bir gap alohida qatorda, qo'shtirnoq ichida va oxirida vergul bilan yoziladi.
Gaplar tasodifiy tartibda, har bir necha soniyada almashib turadi
(oraliq: bot/handlers/common.py dagi TICK_SECONDS).

  DOWNLOAD — havoladan video/audio yuklab olinayotganda
  CONVERT  — fayl qayta ishlanayotganda (audio ajratish, krujok, MP3 ga o'tkazish, muqova)
  UPLOAD   — tayyor fayl Telegramga yuborilayotganda
  QUEUE    — foydalanuvchi navbatda turganda
"""

DOWNLOAD = (
    "Sabr qiling, ishlayapman… 🐢",
    "Videoni internetdan tortib olyapman, sim uzilib ketmasa bo'ldi 🪢",
    "Baytlarni bittalab tashiyapman 🐜",
    "Serverim kichkina, lekin ko'ngli katta 💪",
    "Choy ichib turing, men yetkazaman ☕",
    "Video og'ir ekan, belim og'rib qoldi 😮‍💨",
    "Internet simini qo'lda aylantiryapman 🚲",
    "Kambag'al serverda ishlaydi degani yurak urmaydi deganimasku 🌙",
    "Hali ham shu yerdaman, qochib ketganim yo'q 😅",
    "Megabaytlar yo'lda, probkaga tushib qolishdi 🚗",
    "Videoni piksellab yig'yapman, bittasi ham yo'qolmasin 🧩",
    "Tez, sifatli, bepul — uchtasidan ikkitasini tanlang, deyishadi 🤷",
    "Sabrning tagi — sariq oltin ✨",
    "Oz qoldi… (har doim shunaqa deyishadi-ku 😄)",
    "Serverim nafas rostlab oldi, davom etyapmiz 🏃",
    "Shoshgan qiz erga yolchimas, shoshmay qilyapman 😌",
    "Sayt bilan savdolashyapman, tezroq bersin deb (videoni) 🤝",
    "Bu orada bir piyola choy damlab olsangiz ham bo'ladi 🍵",
    "Yuklab bo'lgunimcha sochingiz oqarib ketmaydi, va'da beraman 👴",
    "Men harakat qilyapman, internet esa o'ylanyapti 🤔",
    "Videoning dumi ko'rinib qoldi, tortyapman 🎣",
    "Protsessorim terlab ketdi, lekin taslim bo'lmayman 🥵",
    "Men bepul tarifdaman, tezlik ham shunga yarasha 🥲",
    "Har bir megabayt uchun alohida rahmat aytib olyapman 🙇",
    "Serverim «charchadim» deyapti, men «chida» deyapman 🫠",
    "Videoni yelkamda ko'tarib kelyapman, yo'l uzoq ekan 🏔",
)

CONVERT = (
    "Faylni qozonda qaynatyapman, pishay deb qoldi 🍲",
    "Ovoz bilan tasvirni avaylab ajratyapman ✂️",
    "Protsessorim terlab ketdi, lekin taslim bo'lmayman 🥵",
    "Kadrlarni bittalab aylantiryapman 🎞",
    "Serverim bitta yadro bilan qahramonlik qilyapti 🦸",
    "Sifatni buzmaslikka harakat qilyapman, qo'lim qaltirayapti 🫣",
    "Ventilyatorim shamol tegirmoniga aylandi 🌬",
    "Oz qoldi, oxirgi vintlarni burayapman 🔧",
    "Sabr qiling, usta ishlayapti 👨‍🔧",
    "Notalarni tartib bilan terib chiqyapman 🎼",
    "Shoshilsam buzib qo'yaman, sekin-sekin qilyapman 😌",
    "Kambag'al server ham mehnatdan qochmaydi 💪",
    "Faylni dazmollayapman, burishgan joyi qolmasin 🧺",
)

UPLOAD = (
    "Faylni qopga solib Telegramga olib boryapman 🎒",
    "Telegram eshigini taqillatyapman, ochishsin 🚪",
    "Pochtachi yo'lda, manzilni adashtirmasa bo'ldi 📬",
    "Oxirgi megabaytlar eng og'iri bo'ladi 🏋️",
    "Yetkazib berish bepul, lekin sekin 🛵",
    "Hozir tushadi, telefoningizdan ko'zingizni uzmang 👀",
    "Fayl yo'lda, svetoforda turib qoldi 🚦",
    "Telegramga «qabul qilib ol» deb yalinyapman 🙏",
    "Oz qoldi, oxirgi qadamlar 👣",
    "Yukni tushiryapman, ehtiyot bo'lib 📦",
)

QUEUE = (
    "Navbat sekin, lekin adolatli 😄",
    "Oldingizdagilar tugashi bilan sizga o'taman 🙏",
    "Serverim bir vaqtda ko'p ish ko'tara olmaydi, kechirasiz 🥲",
    "Poliklinika navbatidan baribir tezroq 😅",
    "Sizni unutganim yo'q, navbatingiz yaqinlashyapti 👀",
    "Navbatda turish ham bir san'at 🎭",
    "Oldingizdagi odam katta fayl olib kelgan ekan 😬",
    "Serverim ikki qo'lli, uchinchi ishni ko'tarolmaydi 🤹",
    "Joyingizni hech kimga bermayman, xotirjam bo'ling 🪑",
    "Navbat — kambag'al serverning taqdiri 🌙",
)
