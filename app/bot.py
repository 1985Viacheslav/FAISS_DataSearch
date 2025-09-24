import os
from dotenv import load_dotenv
import logging
from typing import Optional

import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes


load_dotenv(dotenv_path=os.getenv("ENV_FILE", None))

ENV = os.getenv("ENV", "development").lower()
API_BASE = os.getenv("API_BASE", "http://localhost:8000")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        (
            "Привет! Я ищу подходящие резюме по описанию вакансии.\n\n"
            "Как пользоваться:\n"
            "1) Базовый поиск по тексту:\n"
            "   /find <текст вакансии>\n\n"
            "2) Поиск с географией и количеством результатов:\n"
            "   /find <текст> | <регион> | <N>\n"
            "   где <регион> — часть названия местности (например, Москва),\n"
            "       <N> — сколько резюме вернуть (по умолчанию 5).\n\n"
            "Примеры:\n"
            "• /find python backend\n"
            "• /find data scientist | Санкт-Петербург | 10\n\n"
            "Советы: формулируйте требования списком ключевых слов.\n"
            "Гео-совпадение повышает итоговый рейтинг."
        )
    )


async def find(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.args:
        await update.message.reply_text("Укажите текст после /find")
        return

    # Формат: текст | регион | top_k
    raw = " ".join(context.args)
    parts = [p.strip() for p in raw.split("|")]
    query = parts[0]
    user_region: Optional[str] = parts[1] if len(parts) > 1 and parts[1] else None
    try:
        top_k = int(parts[2]) if len(parts) > 2 else 5
    except ValueError:
        top_k = 5

    payload = {
        "query": query,
        "top_k": top_k,
        "user_region": user_region,
        "weight_text": 0.7,
        "weight_geo": 0.3,
    }

    async with httpx.AsyncClient(timeout=60) as client:
        try:
            resp = await client.post(f"{API_BASE}/search", json=payload)
            resp.raise_for_status()
        except Exception as e:
            await update.message.reply_text(f"Ошибка запроса к API: {e}")
            return

    data = resp.json()
    items = data.get("items", [])
    meta = data.get("meta", {})
    if not items:
        await update.message.reply_text("Ничего не найдено")
        return

    lines = [f"Найдено: {len(items)} (geo_matches={meta.get('geo_matches',0)})\n"]
    for i, it in enumerate(items, 1):
        lines.append(
            f"{i}. score={it['score_final']:.3f} (t={it['score_text']:.2f}, g={it['score_geo']:.0f})\n"
            f"idx={it['row_index']}\n{it['snippet']}\n"
        )
    await update.message.reply_text("\n".join(lines)[:3500])


def main() -> None:
    if not TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN не задан")
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("find", find))
    # run_polling управляет внутренним событийным циклом сам
    app.run_polling()


if __name__ == "__main__":
    main()


