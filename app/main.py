import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart
from aiogram.types import Message, WebAppInfo, KeyboardButton, ReplyKeyboardMarkup
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

load_dotenv()
BASE = Path(__file__).resolve().parent
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBAPP_URL = os.getenv("WEBAPP_URL", "https://your-domain.example").strip()
FRAGMENT_PRICE_URL = os.getenv("FRAGMENT_PRICE_URL", "https://api.fragment-api.space/api/v1/prices")
TON_RUB_URL = os.getenv("TON_RUB_URL", "https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=rub")
MANUAL_TON_PER_50 = float(os.getenv("MANUAL_TON_PER_50_STARS", "1"))
DEFAULT_MARKUP = float(os.getenv("DEFAULT_MARKUP_PERCENT", "25"))

async def fetch_json(url: str):
    async with httpx.AsyncClient(timeout=8, follow_redirects=True) as client:
        response = await client.get(url, headers={"User-Agent": "Fragment-Converting/1.0"})
        response.raise_for_status()
        return response.json()

def find_number(obj, keys):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in keys and isinstance(v, (int, float, str)):
                try:
                    n = float(v)
                    if n > 0:
                        return n
                except (ValueError, TypeError):
                    pass
        for v in obj.values():
            n = find_number(v, keys)
            if n:
                return n
    elif isinstance(obj, list):
        for v in obj:
            n = find_number(v, keys)
            if n:
                return n
    return None

async def get_rates():
    result = {
        "ton_rub": None,
        "ton_per_50_stars": None,
        "fragment_live": False,
        "ton_live": False,
        "fragment_note": "ÐÐµÑ Ð¿Ð¾Ð´ÑÐ²ÐµÑÐ¶Ð´ÑÐ½Ð½Ð¾Ð¹ ÐºÐ¾ÑÐ¸ÑÐ¾Ð²ÐºÐ¸; Ð¸ÑÐ¿Ð¾Ð»ÑÐ·ÑÐµÑÑÑ ÑÑÑÐ½Ð¾Ðµ Ð·Ð½Ð°ÑÐµÐ½Ð¸Ðµ",
        "ton_note": "ÐÑÑÑ TON/RUB Ð½ÐµÐ´Ð¾ÑÑÑÐ¿ÐµÐ½",
        "fragment_source": FRAGMENT_PRICE_URL,
    }
    try:
        data = await fetch_json(TON_RUB_URL)
        ton = data.get("the-open-network", {}).get("rub")
        if isinstance(ton, (int, float)) and ton > 0:
            result["ton_rub"] = float(ton)
            result["ton_live"] = True
            result["ton_note"] = "TON/RUB: CoinGecko"
    except Exception:
        pass
    try:
        data = await fetch_json(FRAGMENT_PRICE_URL)
        # API schemas can change. Only accept clearly named TON-per-Star fields.
        per_star = find_number(data, {"unit_ton", "ton_per_star", "price_per_star_ton"})
        per_50 = find_number(data, {"price_50_ton", "ton_per_50_stars", "stars_50_ton"})
        if per_50:
            result["ton_per_50_stars"] = per_50
            result["fragment_live"] = True
            result["fragment_note"] = "ÐÐ¾ÑÐ¸ÑÐ¾Ð²ÐºÐ° Ð¿Ð¾Ð»ÑÑÐµÐ½Ð° Ð¸Ð· Ð½ÐµÐ·Ð°Ð²Ð¸ÑÐ¸Ð¼Ð¾Ð³Ð¾ Fragment API"
        elif per_star:
            result["ton_per_50_stars"] = per_star * 50
            result["fragment_live"] = True
            result["fragment_note"] = "ÐÐ¾ÑÐ¸ÑÐ¾Ð²ÐºÐ° Ð¿Ð¾Ð»ÑÑÐµÐ½Ð° Ð¸Ð· Ð½ÐµÐ·Ð°Ð²Ð¸ÑÐ¸Ð¼Ð¾Ð³Ð¾ Fragment API"
    except Exception:
        pass
    if not result["ton_per_50_stars"]:
        result["ton_per_50_stars"] = MANUAL_TON_PER_50
    return result

@asynccontextmanager
async def lifespan(app):
    yield
    if bot:
        await bot.session.close()

app = FastAPI(title="FRAGMENT-CONVERTING", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

@app.get("/")
async def index():
    return FileResponse(BASE / "static" / "index.html")

@app.get("/api/rates")
async def rates():
    return await get_rates()

if BOT_TOKEN:
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher()

    @dp.message(CommandStart())
    async def start(message: Message):
        keyboard = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="ÐÑÐºÑÑÑÑ ÐºÐ°Ð»ÑÐºÑÐ»ÑÑÐ¾Ñ", web_app=WebAppInfo(url=WEBAPP_URL))]],
            resize_keyboard=True,
            is_persistent=True,
        )
        await message.answer(
            "FRAGMENT-CONVERTING\\nÐÐ°Ð»ÑÐºÑÐ»ÑÑÐ¾Ñ Stars â TON â RUB.\\nÐÐ°Ð¶Ð¼Ð¸ ÐºÐ½Ð¾Ð¿ÐºÑ Ð½Ð¸Ð¶Ðµ.",
            reply_markup=keyboard,
        )
else:
    bot = None
    dp = None

async def run_bot():
    if bot and dp:
        await dp.start_polling(bot)

async def main():
    config = uvicorn.Config(app, host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "8000")))
    server = uvicorn.Server(config)
    tasks = [asyncio.create_task(server.serve())]
    if bot and dp:
        tasks.append(asyncio.create_task(run_bot()))
    await asyncio.gather(*tasks)

if __name__ == "__main__":
    asyncio.run(main())
