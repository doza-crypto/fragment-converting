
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
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
FRAGMENT_PRICE_URL = os.getenv(
    "FRAGMENT_PRICE_URL",
    "https://api.fragment-api.space/api/v1/prices"
)
TON_RUB_URL = os.getenv(
    "TON_RUB_URL",
    "https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=rub"
)
MANUAL_TON_PER_50 = float(os.getenv("MANUAL_TON_PER_50_STARS", "1"))

bot = Bot(BOT_TOKEN) if BOT_TOKEN else None
dp = Dispatcher() if bot else None


async def fetch_json(url):
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get(url)
        response.raise_for_status()
        return response.json()


async def get_rates():
    result = {
        "ton_rub": None,
        "ton_per_50_stars": MANUAL_TON_PER_50,
        "fragment_live": False,
        "ton_live": False,
        "fragment_note": "Используется ручной курс Stars",
        "ton_note": "Курс TON/RUB недоступен",
    }

    try:
        data = await fetch_json(TON_RUB_URL)
        value = data.get("the-open-network", {}).get("rub")
        if isinstance(value, (int, float)) and value > 0:
            result["ton_rub"] = float(value)
            result["ton_live"] = True
            result["ton_note"] = "Курс TON/RUB получен из CoinGecko"
    except Exception:
        pass

    # Независимый источник. Его формат и доступность не гарантированы.
    try:
        data = await fetch_json(FRAGMENT_PRICE_URL)
        if isinstance(data, dict):
            value = data.get("ton_per_50_stars")
            if isinstance(value, (int, float)) and value > 0:
                result["ton_per_50_stars"] = float(value)
                result["fragment_live"] = True
                result["fragment_note"] = "Получена котировка из стороннего API"
    except Exception:
        pass

    return result


@asynccontextmanager
async def lifespan(app):
    yield
    if bot:
        await bot.session.close()


app = FastAPI(title="FRAGMENT-CONVERTING", lifespan=lifespan)

app.mount(
    "/static",
    StaticFiles(directory=BASE / "static"),
    name="static"
)


@app.get("/")
async def index():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/api/rates")
async def rates():
    return await get_rates()


if bot and dp:
    @dp.message(CommandStart())
    async def start(message: Message):
        if not WEBAPP_URL.startswith("https://"):
            await message.answer(
                "Калькулятор пока не настроен. Попробуй позже."
            )
            return

        keyboard = ReplyKeyboardMarkup(
            keyboard=[[
                KeyboardButton(
                    text="Открыть калькулятор",
                    web_app=WebAppInfo(url=WEBAPP_URL)
                )
            ]],
            resize_keyboard=True,
        )

        await message.answer(
            "FRAGMENT-CONVERTING\nКалькулятор Stars → TON → RUB.",
            reply_markup=keyboard,
        )


async def run_bot():
    if bot and dp:
        await dp.start_polling(bot)


async def main():
    config = uvicorn.Config(
        app,
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
    )
    server = uvicorn.Server(config)

    tasks = [asyncio.create_task(server.serve())]

    if bot and dp:
        tasks.append(asyncio.create_task(run_bot()))

    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
