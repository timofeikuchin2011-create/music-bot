import asyncio
import os
import socket
import threading
import traceback
from flask import Flask
from aiogram import Bot, Dispatcher, types
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import Command
from aiogram.types import FSInputFile
import yt_dlp

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.environ.get("BOT_TOKEN")
DOWNLOAD_DIR = "downloads"

if not os.path.exists(DOWNLOAD_DIR):
    os.makedirs(DOWNLOAD_DIR)

# Кастомная сессия: принудительный IPv4 и увеличенный таймаут
class IPv4HardenedAiohttpSession(AiohttpSession):
    def __init__(self, timeout: int = 120, pool_limit: int = 100) -> None:
        super().__init__(timeout=timeout)
        self._connector_init.update({
            "family": socket.AF_INET,
            "limit": pool_limit,
            "limit_per_host": min(50, pool_limit),
            "ttl_dns_cache": 300,
            "enable_cleanup_closed": True,
        })

session = IPv4HardenedAiohttpSession(timeout=120)
bot = Bot(token=BOT_TOKEN, session=session)
dp = Dispatcher()

# --- ЗАГЛУШКА ДЛЯ RENDER ---
web_app = Flask(__name__)

@web_app.route('/')
def health():
    return "Bot is running!", 200

def run_web():
    port = int(os.environ.get("PORT", 8080))
    web_app.run(host='0.0.0.0', port=port)

# --- ЛОГИКА БОТА ---
def download_audio(query: str) -> str:
    search_query = f"scsearch1:{query}"

    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': os.path.join(DOWNLOAD_DIR, '%(title)s.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
        'noplaylist': True,
        'retries': 3,
        'socket_timeout': 30,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '128',
        }],
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(search_query, download=True)
        if 'entries' in info and info['entries']:
            info = info['entries'][0]
        else:
            raise Exception("Ничего не найдено на SoundCloud")

        base_path = ydl.prepare_filename(info)
        mp3_path = os.path.splitext(base_path)[0] + '.mp3'

        if os.path.exists(mp3_path):
            return mp3_path
        if os.path.exists(base_path):
            return base_path
        raise Exception(f"Файл не найден после скачивания: {mp3_path}")

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! 🎵 Напиши мне название песни и исполнителя, и я найду и пришлю аудио из SoundCloud."
    )

@dp.message()
async def handle_music_request(message: types.Message):
    query = message.text.strip()
    if not query:
        return

    msg = await message.answer(f"🔎 Ищу: {query}...")
    file_path = None
    try:
        loop = asyncio.get_running_loop()
        file_path = await loop.run_in_executor(None, download_audio, query)

        if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            await msg.edit_text("❌ Не удалось скачать файл.")
            return

        file_size = os.path.getsize(file_path)
        print(f"Файл готов: {file_path} ({file_size / 1024 / 1024:.2f} МБ)", flush=True)

        if file_size > 45 * 1024 * 1024:
            await msg.edit_text("❌ Файл больше 45 МБ, Telegram не примет.")
            os.remove(file_path)
            return

        await msg.edit_text("📤 Отправляю...")

        audio_file = FSInputFile(file_path)
        for attempt in range(1, 4):
            try:
                await message.answer_audio(
                    audio=audio_file,
                    caption=f"🎧 {query}",
                    request_timeout=120,
                )
                break
            except Exception as send_err:
                print(f"Попытка отправки {attempt}/3 не удалась: {send_err}", flush=True)
                if attempt == 3:
                    raise
                await asyncio.sleep(2)

        await msg.delete()
        os.remove(file_path)

    except Exception as e:
        print(f"Ошибка: {e}", flush=True)
        traceback.print_exc()
        await msg.edit_text("❌ Ошибка при скачивании или отправке.")
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass

async def main():
    threading.Thread(target=run_web, daemon=True).start()
    try:
        await dp.start_polling(bot, drop_pending_updates=True)
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
