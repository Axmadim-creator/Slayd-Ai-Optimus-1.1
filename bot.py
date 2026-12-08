import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
import uvicorn

# ================= SOZLAMALAR =================
BOT_TOKEN = "SIZNING_BOT_TOKENINGIZ"
# Serveringizning HTTPS manzili (lokal test uchun ngrok https manzili)
BASE_URL = "https://sizning-domeningiz.uz"
ADMIN_ID = 123456789  # O'zingizning Telegram ID raqamingiz
# ==============================================

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


# 1. /start komandasi
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    web_app_url = f"{BASE_URL}/"

    # Pastki menyu tugmasi (sendData ishlashi uchun eng qulay usul)
    reply_kb = ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="🚀 Slayd AI Optimus 1.1",
                    web_app=WebAppInfo(url=web_app_url),
                )
            ]
        ],
        resize_keyboard=True,
    )

    # Xabar ostidagi tugma
    inline_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🌐 Ilovani ochish",
                    web_app=WebAppInfo(url=web_app_url),
                )
            ]
        ]
    )

    await message.answer(
        f"Assalomu alaykum, <b>{message.from_user.first_name}</b>!\n\n"
        "<b>Slayd AI Optimus 1.1</b> — taqdimot, referat, mustaqil ish va "
        "o‘quv materiallarini tez va sifatli tayyorlash platformasi.\n\n"
        "Boshlash uchun pastdagi tugmani bosing 👇",
        parse_mode="HTML",
        reply_markup=reply_kb,
    )
    await message.answer("Yoki ushbu tugma orqali oching:", reply_markup=inline_kb)


# 2. Web App'dan Telegram.WebApp.sendData() orqali kelgan ma'lumotni ushlash
@dp.message(F.web_app_data)
async def handle_webapp_data(message: types.Message):
    raw_data = message.web_app_data.data
    try:
        data = json.loads(raw_data)
        action = data.get("action", "order")

        # To'lov cheki yoki balans to'ldirish so'rovi bo'lsa
        if action == "topup":
            amount = data.get("amount", 0)
            await message.answer(
                f"💳 <b>Balans to‘ldirish so‘rovi qabul qilindi!</b>\n"
                f"Summa: <b>{amount:,} so‘m</b>\n"
                f"Admin tasdiqlashini kuting.",
                parse_mode="HTML",
            )
            await bot.send_message(
                ADMIN_ID,
                f"💰 <b>Yangi to‘lov so‘rovi!</b>\n"
                f"Foydalanuvchi: {message.from_user.full_name} (<code>{message.from_user.id}</code>)\n"
                f"Summa: <b>{amount:,} so‘m</b>",
                parse_mode="HTML",
            )
            return

        # Asosiy xizmat buyurtmasi (Slayd, Referat, Kurs ishi va h.k.)
        tool = data.get("tool", "Xizmat")
        topic = data.get("topic", "Kiritilmagan")
        lang = data.get("lang", "O'zbekcha")
        pages = data.get("pages", data.get("count", "-"))
        price = data.get("price", 0)

        await message.answer(
            f"✅ <b>Buyurtmangiz qabul qilindi!</b>\n\n"
            f"🛠 <b>Yo‘nalish:</b> {tool}\n"
            f"📌 <b>Mavzu:</b> {topic}\n"
            f"🌐 <b>Til:</b> {lang}\n"
            f"📄 <b>Hajm:</b> {pages}\n"
            f"💰 <b>Narxi:</b> {price:,} so‘m\n\n"
            f"⏳ <i>Sun'iy intellekt ishni boshladi. Tayyor fayl shu yerga yuboriladi...</i>",
            parse_mode="HTML",
        )

        # TODO: Shu yerda AI generatsiya funksiyasini ishga tushiring

    except Exception as e:
        logging.error(f"WebApp data xatosi: {e}")
        await message.answer(f"Ma'lumot qabul qilindi:\n<code>{raw_data}</code>", parse_mode="HTML")


# ================= FASTAPI (WEB APP SERVERI) =================
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Bot pollingini fon rejimida ishga tushirish
    polling_task = asyncio.create_task(dp.start_polling(bot))
    yield
    polling_task.cancel()
    await bot.session.close()


app = FastAPI(lifespan=lifespan)


# index.html sahifasini ochib berish
@app.get("/", response_class=HTMLResponse)
async def serve_webapp():
    html_file = Path(__file__).parent / "index.html"
    if not html_file.exists():
        return HTMLResponse("<h1>index.html fayli topilmadi!</h1>", status_code=404)
    return HTMLResponse(content=html_file.read_text(encoding="utf-8"))


# Agar index.html ichida apiUrl orqali fetch() POST so'rov yuborilsa
@app.post("/api/order")
async def api_order(request: Request):
    data = await request.json()
    user_id = data.get("user_id")
    topic = data.get("topic", "Noma'lum")
    tool = data.get("tool", "Slayd")

    if user_id:
        try:
            await bot.send_message(
                int(user_id),
                f"✅ <b>API orqali buyurtma qabul qilindi!</b>\n"
                f"🛠 <b>Xizmat:</b> {tool}\n"
                f"📌 <b>Mavzu:</b> {topic}\n"
                f"⏳ <i>Tayyorlanmoqda...</i>",
                parse_mode="HTML",
            )
        except Exception as e:
            logging.error(f"Xabar yuborishda xato: {e}")

    return JSONResponse({"status": "ok", "message": "Buyurtma qabul qilindi"})


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
