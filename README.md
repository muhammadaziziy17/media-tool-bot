# Media bot

Telegram bot: videodan audio ajratadi, videoni dumaloq video (krujok) qiladi, audio muqovasini
almashtiradi va YouTube / Instagram / TikTok havolalarini video yoki audio ko'rinishida yuklab beradi.

## Imkoniyatlar

| Nima yuborasiz | Bot nima qiladi |
| --- | --- |
| Video (yoki video fayl, GIF, krujok) | Ikki tugma: **Audio qilish** (MP3) va **Dumaloq video** |
| Audio | Uch tugma: **Muqova rasmi**, **Nomi**, **Ijrochi** — keyin rasm yoki yangi matn yuborasiz |
| Audioga javob (reply) qilib rasm | Tugmasiz, darhol muqova qilib qo'yadi |
| YouTube / Instagram / TikTok havolasi | Ikki tugma: **Video** yoki **Audio** |

Bot yuborgan har bir audio ostida ham shu tugmalar bor — videodan ajratilgan yoki havoladan
yuklangan musiqaning ham rasmi, nomi va ijrochisini o'zgartirish mumkin. O'zgarishlar faylning
ichiga yoziladi (MP3 va M4A qayta kodlanmaydi, sifat yo'qolmaydi), o'zgartirilmagan narsalar saqlanadi.

Ish cho'zilsa yoki navbat bo'lsa, holat xabari har 5 soniyada yangilanadi: navbatdagi o'rin,
o'tgan vaqt va sabr so'rovchi hazil gaplar ko'rsatiladi.

## Cheklovlar

- Telegram qoidasi: bot **20 MB gacha** faylni qabul qila oladi va **50 MB gacha** faylni yubora oladi.
  Havoladan yuklangan video sig'masa, sifat avtomatik pasaytiriladi (1080p → 720p → 480p → 360p → 240p → 144p)
  va bot nega past sifatda yuborganini tushuntiradi. 20 MB dan katta audioni qayta tahrirlab bo'lmaydi.
- Dumaloq video 60 soniyadan oshmaydi — uzun videoning boshi olinadi.
- YouTube va Instagram ba'zan hosting serverlaridan kelgan so'rovlarni "login qiling" deb rad etadi.
  Bunday holda pastdagi `YTDLP_COOKIES_B64` yoki `YTDLP_PROXY` yordam beradi.
- TikTok O'zbekiston tarmoqlarida bloklangan: o'z kompyuteringizda sinasangiz TikTok havolalari ochilmaydi
  (`YTDLP_PROXY` kerak bo'ladi). Chet eldagi hosting serverida bu muammo bo'lmasligi kerak.

## O'z kompyuteringizda ishga tushirish

Kerak: Python 3.11+, [ffmpeg](https://ffmpeg.org/download.html) — `ffmpeg.exe`, `ffprobe.exe` va DLL fayllarini
loyihadagi `bin/` papkasiga qo'ysangiz, bot ularni o'zi topadi (yoki `winget install Gyan.FFmpeg`).
YouTube uchun [Deno](https://deno.com) yoki Node.js.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # ichiga BOT_TOKEN ni yozing (@BotFather dan olinadi)
.\.venv\Scripts\python -m bot
```

Kompyuterda bot polling rejimida ishlaydi, hostingda esa avtomatik webhook rejimiga o'tadi.

## Hostingga joylash

Bot webhook orqali ishlaydi: xabar yo'q paytda server uxlaydi va resurs sarflamaydi, Telegram
so'rov yuborganda o'zi uyg'onadi (uyg'onish bir necha soniya oladi). Bepul limitni tejaydigan narsa shu.

### Railway (bepul tarif bor)

Bepul tarifda oyiga 1 $ lik resurs beriladi, karta so'ralmaydi. Limit tugasa, bot keyingi oygacha to'xtaydi.

1. Loyihani GitHub'ga yuklang (`.env` fayli yuklanmaydi — `.gitignore` da turibdi).
2. [railway.com](https://railway.com) → **New Project → Deploy from GitHub repo** → shu repozitoriyni tanlang.
   Railway `Dockerfile` ni o'zi topadi.
3. **Variables** bo'limida qo'shing: `BOT_TOKEN` = tokeningiz, `ALLOWED_USERS` = ruxsat berilgan ID lar, `PORT` = `8080`, `MAX_JOBS` = `1`.
4. **Settings → Networking → Generate Domain**, port: `8080`.
5. Domen yaratilgach xizmatni bir marta **Redeploy** qiling — bot domenni o'qib, webhookni o'zi o'rnatadi.
6. **Settings** da **Serverless** (uxlash) yoqilganini tekshiring.

### Fly.io

Yangi akkauntlar uchun doimiy bepul tarif yo'q: qisqa sinov muddatidan keyin karta ulash kerak va
ishlatilgan soniyalar uchun haq olinadi. Bot uxlab turgani uchun xarajat juda kichik bo'ladi, lekin nol emas.

```powershell
fly auth login
fly launch --no-deploy        # fly.toml dagi sozlamalarni saqlang, app nomini o'zgartiring
fly secrets set BOT_TOKEN=123456:ABC... ALLOWED_USERS="111111111,222222222"
fly deploy --ha=false         # bitta mashina yetarli
```

Webhook manzili (`https://<app>.fly.dev/webhook`) avtomatik o'rnatiladi.

## Sozlamalar (env)

| O'zgaruvchi | Vazifasi |
| --- | --- |
| `BOT_TOKEN` | Majburiy. @BotFather bergan token |
| `ALLOWED_USERS` | Botdan foydalana oladigan Telegram ID lar, vergul bilan. Bo'sh bo'lsa bot hamma uchun ochiq |
| `ADMIN_CONTACT` | Ruxsati yo'q foydalanuvchiga ko'rsatiladigan manzil (standart `@ismlvmz`) |
| `LOG_DIR` | Log fayllari papkasi (standart: loyihadagi `logs/`, fayl: `logs/bot.log`) |
| `MAX_JOBS` | Bir vaqtda bajariladigan og'ir ishlar soni (standart 2; kichik serverda 1) |
| `FFMPEG_THREADS` | Video kodlashdagi oqimlar soni (standart 2). Kam oqim — kam xotira |
| `WEBHOOK_URL` | Webhook uchun asosiy manzil. Railway va Fly.io da avtomatik aniqlanadi |
| `USE_POLLING` | `1` bo'lsa hostingda ham polling ishlatiladi (server uxlamaydi) |
| `YTDLP_COOKIES_B64` | Brauzerdan eksport qilingan `cookies.txt` ning base64 ko'rinishi |
| `YTDLP_PROXY` | yt-dlp uchun proksi, masalan `socks5://user:pass@host:port` |

`cookies.txt` ni base64 ga o'tkazish:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("cookies.txt"))
```

## Agar biror sayt yuklanmay qolsa

Saytlar tez-tez o'zgaradi. `yt-dlp` versiyasi ataylab qotirilmagan — xizmatni qayta deploy qilsangiz,
eng yangi versiya o'rnatiladi va ko'p hollarda muammo shu bilan hal bo'ladi.
