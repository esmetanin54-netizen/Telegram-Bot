import asyncio
import os
import base64
import httpx
from collections import defaultdict, deque

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# 🧠 память диалога
memory = defaultdict(lambda: deque(maxlen=12))
tasks_storage = {}

SYSTEM_PROMPT = (
    "Ты умный помощник 🤖✨. "
    "Отвечай подробно, красиво и с эмодзи. "
    "Если есть задача — решай строго только нужную."
)


# ---------------- START ----------------
@dp.message(CommandStart())
async def start(message: types.Message):
    await message.answer(
        "👋 Привет!\n"
        "📸 Кидай фото с задачами\n"
        "💬 Пиши: 'реши 3 задачу'\n"
        "🧠 Я помню диалог"
    )


# ---------------- RESET ----------------
@dp.message(Command("reset"))
async def reset(message: types.Message):
    memory[message.from_user.id].clear()
    tasks_storage.pop(message.from_user.id, None)
    await message.answer("🧹 Всё очищено")


# ---------------- IMAGE → BASE64 ----------------
async def image_to_base64(photo: types.PhotoSize) -> str:
    file = await bot.download(photo)
    data = file.read()
    return base64.b64encode(data).decode("utf-8")


# ---------------- OPENROUTER (TEXT + IMAGE) ----------------
async def ask_ai(user_id: int, content: list):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(memory[user_id])
    messages.append({"role": "user", "content": content})

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }

    data = {
        "model": "openai/gpt-4o-mini",
        "messages": messages
    }

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(OPENROUTER_URL, headers=headers, json=data)

        if resp.status_code == 200:
            answer = resp.json()["choices"][0]["message"]["content"]

            memory[user_id].append({"role": "assistant", "content": answer})
            return answer

        return f"❌ API ошибка: {resp.status_code}\n{resp.text}"

    except httpx.ReadTimeout:
        return "⏳ Долго думаю… попробуй ещё раз"
    except Exception as e:
        return f"⚠️ Ошибка: {e}"


# ---------------- PHOTO HANDLER (VISION) ----------------
@dp.message(F.photo)
async def handle_photo(message: types.Message):
    photo = message.photo[-1]

    await message.answer("🖼️ Анализирую изображение...")

    img_b64 = await image_to_base64(photo)

    content = [
        {
            "type": "text",
            "text": "Распознай все задачи на фото и структурируй их по номерам."
        },
        {
            "type": "image_url",
            "image_url": f"data:image/jpeg;base64,{img_b64}"
        }
    ]

    answer = await ask_ai(message.from_user.id, content)

    tasks_storage[message.from_user.id] = answer

    await message.answer(
        f"📄 Я увидел задачи:\n\n{answer}\n\n"
        "💬 Теперь напиши: 'реши 3 задачу'"
    )


# ---------------- TEXT HANDLER ----------------
@dp.message()
async def handle_text(message: types.Message):
    user_id = message.from_user.id
    text = message.text

    if not text:
        return

    await message.answer("💭 Думаю...")

    # если есть задачи и просят решить
    if user_id in tasks_storage and "реши" in text.lower():
        prompt = [
            {
                "type": "text",
                "text": f"""
Вот задачи:
{tasks_storage[user_id]}

Пользователь просит:
{text}

Реши только нужную задачу подробно.
"""
            }
        ]
        reply = await ask_ai(user_id, prompt)
    else:
        memory[user_id].append({"role": "user", "content": text})
        reply = await ask_ai(user_id, [{"type": "text", "text": text}])

    await message.answer(reply)


# ---------------- RUN ----------------
async def main():
    print("🤖 Bot started (VISION MODE)")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())