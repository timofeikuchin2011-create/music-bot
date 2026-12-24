import asyncio
import os
import threading
import shutil
import traceback
from flask import Flask
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import FSInputFile
import yt_dlp

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.environ.get("BOT_TOKEN")
DOWNLOAD_DIR = "downloads"

if not os.path.exists(DOWNLOAD_DIR):
    os.makedirs(DOWNLOAD_DIR)

bot = Bot(token=BOT_TOKEN)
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
    search_query = f"ytsearch1:{query} audio"

    src_cookies = '/etc/secrets/cookies.txt'
    dst_cookies = 'cookies_working.txt'

    if os.path.exists(src_cookies):
        shutil.copy2(src_cookies, dst_cookies)
        cookie_path = dst_cookies
    else:
        cookie_path = None

    ydl_opts = {
        'format': 'bestaudio/best',
        'cookiefile': cookie_path,
        # Принудительно используем IPv4
        'source_address': '0.0.0.0',
        # Увеличиваем таймауты и добавляем задержки
        'socket_timeout': 60,
        'sleep_requests': 2,
        'retries': 3,
        # Явно указываем JS-рантаймы
        'js_runtimes': {
            'deno': {'path': None},
            'node': {'path': None},
        },
        'remote_components': {'ejs:github'},
        'extractor_args': {
            'youtubepot-bgutilhttp': {
                'base_url': ['http://127.0.0.1:4416'],
            },
            'youtube': {
                # Расширенный список клиентов
                'player_client': ['tv_simply', 'web_safari', 'mweb', 'android'],
            },
        },
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
        'outtmpl': os.path.join(DOWNLOAD_DIR, '%(title)s.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
        'noplaylist': True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(search_query, download=True)
        if 'entries' in info:
            info = info['entries'][0]
        base_path = ydl.prepare_filename(info)
        mp3_path = os.path.splitext(base_path)[0] + '.mp3'
        if os.path.exists(mp3_path):
            return mp3_path
        return base_path

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! 🎵 Напиши мне название песни и исполнителя, и я пришлю аудио."
    )

@dp.message()
async def handle_music_request(message: types.Message):
    query = message.text.strip()
    if not query:
        return

    msg = await message.answer(f"🔎 Ищу: {query}...")
    try:
        loop = asyncio.get_running_loop()
        file_path = await loop.run_in_executor(None, download_audio, query)

        if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            await msg.edit_text("❌ Не удалось скачать файл.")
            return

        if os.path.getsize(file_path) > 50 * 1024 * 1024:
            await msg.edit_text("❌ Файл больше 50 МБ.")
            os.remove(file_path)
            return

        await msg.edit_text("📤 Отправляю...")
        audio_file = FSInputFile(file_path)
        await message.answer_audio(audio=audio_file, caption=f"🎧 {query}")
        await msg.delete()
        os.remove(file_path)

    except Exception as e:
        print(f"Ошибка: {e}")
        traceback.print_exc()
        await msg.edit_text("❌ Ошибка при скачивании.")

async def main():
    threading.Thread(target=run_web, daemon=True).start()
    await dp.start_polling(bot, drop_pending_updates=True)

if __name__ == "__main__":
    asyncio.run(main())
