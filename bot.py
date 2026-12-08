import asyncio
import json
import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.types import (
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from docx import Document
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from openai import OpenAI
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt
import uvicorn

# ================= SOZLAMALAR (Environment Variables) =================
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
BASE_URL = os.environ.get("BASE_URL", "https://slayd-ai-optimus-11.vercel.app")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "123456789"))
# ======================================================================

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
ai_client = OpenAI(api_key=OPENAI_API_KEY)
ai_client = OpenAI(api_key=OPENAI_API_KEY)

# ================= AI VA FAYL YARATISH FUNKSIYALARI =================
def generate_ai_content(tool: str, topic: str, lang: str, count: int) -> dict:
    prompt = f"""
    Sen professional akademik yordamchisan. Quyidagi buyurtma bo'yicha strukturaviy material tayyorla:
    - Yo'nalish: {tool}
    - Mavzu: {topic}
    - Til: {lang}
    - Bo'limlar / Slaydlar soni: {count} ta

    Faqat quyidagi JSON formatda javob qaytar (boshqa hech qanday matn yozma):
    {{
        "title": "Asosiy sarlavha",
        "subtitle": "Qisqacha izoh yoki muallif",
        "sections": [
            {{
                "heading": "1-bo'lim sarlavhasi",
                "points": [
                    "Aniq va mazmunli 1-punkt",
                    "Aniq va mazmunli 2-punkt",
                    "Aniq va mazmunli 3-punkt"
                ],
                "paragraph": "Batafsil ilmiy matn (kamida 4-5 ta gapdan iborat)."
            }}
        ]
    }}
    """
    response = ai_client.responses.create(
    model="gpt-4.1-mini",
    input=prompt,
    text={"format": {"type": "json_object"}}
)

raw_text = response.output_text.strip()
raw_text = re.sub(r"^```json\s*|\s*```$", "", raw_text).strip()
return json.loads(raw_text)

def create_pptx(data: dict, filename: str):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    title_slide.shapes.title.text = data.get("title", "Taqdimot")
    if len(title_slide.placeholders) > 1:
        title_slide.placeholders[1].text = data.get("subtitle", "Slayd AI Optimus 1.1")

    for idx, sec in enumerate(data.get("sections", []), start=1):
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        title_shape = slide.shapes.title
        title_shape.text = f"{idx}. {sec.get('heading', '')}"
        title_shape.text_frame.paragraphs[0].font.size = Pt(28)
        title_shape.text_frame.paragraphs[0].font.bold = True
        title_shape.text_frame.paragraphs[0].font.color.rgb = RGBColor(25, 55, 109)

        body_frame = slide.placeholders[1].text_frame
        body_frame.clear()
        for p_idx, point in enumerate(sec.get("points", [])):
            p = body_frame.paragraphs[0] if p_idx == 0 else body_frame.add_paragraph()
            p.text = f"• {point}"
            p.font.size = Pt(20)
            p.space_after = Pt(12)

    prs.save(filename)


def create_docx(data: dict, filename: str):
    doc = Document()
    doc.add_heading(data.get("title", "Hujjat"), level=0)
    if data.get("subtitle"):
        doc.add_paragraph(data.get("subtitle"))

    for idx, sec in enumerate(data.get("sections", []), start=1):
        doc.add_heading(f"{idx}. {sec.get('heading', '')}", level=1)
        if sec.get("paragraph"):
            doc.add_paragraph(sec.get("paragraph"))
        for point in sec.get("points", []):
            doc.add_paragraph(point, style="List Bullet")

    doc.save(filename)


async def process_and_send_file(chat_id: int, tool: str, topic: str, lang: str, count: int):
    safe_name = re.sub(r"[^a-zA-Z0-9_\-]", "_", topic)[:25] or "Slayd_AI"
    is_slide = any(k in tool.lower() for k in ["slayd", "taqdimot", "ppt", "slide"])
    ext = "pptx" if is_slide else "docx"
    file_path = f"/tmp/{safe_name}_{chat_id}.{ext}"

    try:
        content_data = await asyncio.to_thread(generate_ai_content, tool, topic, lang, count)
        if is_slide:
            await asyncio.to_thread(create_pptx, content_data, file_path)
        else:
            await asyncio.to_thread(create_docx, content_data, file_path)

        doc_file = FSInputFile(file_path, filename=f"{safe_name}.{ext}")
        await bot.send_document(
            chat_id=chat_id,
            document=doc_file,
            caption=(
                f"✅ <b>Tayyor bo‘ldi!</b>\n\n"
                f"📌 <b>Mavzu:</b> {topic}\n"
                f"🛠 <b>Tur:</b> {tool}\n"
                f"🌐 <b>Til:</b> {lang}"
            ),
            parse_mode="HTML",
        )
    except Exception as e:
        logging.error(f"Generatsiya xatosi: {e}")
        await bot.send_message(
            chat_id,
            f"❌ Faylni tayyorlashda xatolik yuz berdi: <code>{e}</code>",
            parse_mode="HTML",
        )
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)


# ================= TELEGRAM BOT HANDLERLARI =================
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    reply_kb = ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="🚀 Slayd AI Optimus 1.1",
                    web_app=WebAppInfo(url=BASE_URL),
                )
            ]
        ],
        resize_keyboard=True,
    )

    inline_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🌐 Ilovani ochish",
                    web_app=WebAppInfo(url=BASE_URL),
                )
            ]
        ]
    )

    await message.answer(
        f"Assalomu alaykum, <b>{message.from_user.first_name}</b>!\n\n"
        "<b>Slayd AI Optimus 1.1</b> — taqdimot, referat va mustaqil ishlarni "
        "bir necha soniyada tayyorlab beruvchi AI tizim.\n\n"
        "Boshlash uchun pastdagi tugmani bosing 👇",
        parse_mode="HTML",
        reply_markup=reply_kb,
    )
    await message.answer("Yoki quyidagi tugma orqali oching:", reply_markup=inline_kb)


@dp.message(F.web_app_data)
async def handle_webapp_data(message: types.Message):
    raw_data = message.web_app_data.data
    try:
        data = json.loads(raw_data)
        action = data.get("action", "order")

        if action == "topup":
            amount = data.get("amount", 0)
            await message.answer(
                f"💳 <b>Balans to‘ldirish so‘rovi qabul qilindi!</b>\n"
                f"Summa: <b>{amount} so‘m</b>\n"
                f"Admin tasdiqlashini kuting.",
                parse_mode="HTML",
            )
            try:
                await bot.send_message(
                    ADMIN_ID,
                    f"💰 <b>Yangi to‘lov!</b>\n"
                    f"User: {message.from_user.full_name} (<code>{message.from_user.id}</code>)\n"
                    f"Summa: <b>{amount} so‘m</b>",
                    parse_mode="HTML",
                )
            except Exception:
                pass
            return

        tool = data.get("tool", "Slayd (Taqdimot)")
        topic = data.get("topic", "Mavzu kiritilmagan")
        lang = data.get("lang", "O'zbekcha")
        try:
            count = int(data.get("pages", data.get("count", 8)))
        except ValueError:
            count = 8

        await message.answer(
            f"⏳ <b>Buyurtma qabul qilindi!</b>\n\n"
            f"🛠 <b>Yo‘nalish:</b> {tool}\n"
            f"📌 <b>Mavzu:</b> {topic}\n"
            f"🌐 <b>Til:</b> {lang}\n"
            f"📄 <b>Hajm:</b> {count} ta\n\n"
            f"<i>Gemini AI matnlarni yozib, faylni shakllantirmoqda (15-25 soniya)...</i>",
            parse_mode="HTML",
        )

        asyncio.create_task(
            process_and_send_file(message.chat.id, tool, topic, lang, count)
        )

    except Exception as e:
        logging.error(f"WebApp data xatosi: {e}")
        await message.answer(f"Qabul qilindi:\n<code>{raw_data}</code>", parse_mode="HTML")


# ================= FASTAPI SERVER =================

WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")

@asynccontextmanager
async def lifespan(app: FastAPI):
    await bot.set_webhook(
        url=f"{BASE_URL}/telegram/webhook",
        secret_token=WEBHOOK_SECRET or None
    )
    yield
    await bot.session.close()

app = FastAPI(lifespan=lifespan)

@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    if WEBHOOK_SECRET:
        received = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token"
        )
        if received != WEBHOOK_SECRET:
            return JSONResponse({"ok": False}, status_code=403)

    data = await request.json()
    update = types.Update.model_validate(
        data, context={"bot": bot}
    )
    await dp.feed_update(bot, update)

    return JSONResponse({"ok": True})


@app.get("/", response_class=HTMLResponse)
async def serve_webapp():
    html_file = Path(__file__).parent / "index.html"
    if not html_file.exists():
        return HTMLResponse("<h1>index.html topilmadi</h1>", status_code=404)
    return HTMLResponse(content=html_file.read_text(encoding="utf-8"))


@app.post("/api/order")
async def api_order(request: Request):
    data = await request.json()
    user_id = data.get("user_id")
    tool = data.get("tool", "Slayd (Taqdimot)")
    topic = data.get("topic", "Mavzu")
    lang = data.get("lang", "O'zbekcha")
    count = int(data.get("pages", data.get("count", 8)))

    if user_id:
        chat_id = int(user_id)
        await bot.send_message(
            chat_id,
            f"⏳ <b>Buyurtma qabul qilindi!</b>\n📌 <b>Mavzu:</b> {topic}\n<i>Tayyorlanmoqda...</i>",
            parse_mode="HTML",
        )
        asyncio.create_task(process_and_send_file(chat_id, tool, topic, lang, count))

    return JSONResponse({"status": "ok"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
