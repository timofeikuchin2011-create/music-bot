import asyncio
import os
import re
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import FSInputFile
import yt_dlp

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.environ.get("BOT_TOKEN")
DOWNLOAD_DIR = "downloads"

# Создаем папку для скачивания, если её нет
if not os.path.exists(DOWNLOAD_DIR):
    os.makedirs(DOWNLOAD_DIR)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

def download_audio(query: str) -> str:
    """Синхронная функция скачивания (запускаем в отдельном потоке)"""
    # Ищем на YouTube по запросу
    search_query = f"ytsearch1:{query} audio"
    
    ydl_opts = {
        'format': 'bestaudio/best',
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
        
        # Получаем путь к скачанному файлу (yt-dlp меняет расширение на mp3)
        base_path = ydl.prepare_filename(info)
        mp3_path = os.path.splitext(base_path)[0] + '.mp3'
        return mp3_path

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! 🎵 Напиши мне название песни и исполнителя (например: «Баста — Сансара»), "
        "и я найду и пришлю тебе аудиофайл."
    )

@dp.message()
async def handle_music_request(message: types.Message):
    query = message.text.strip()
    if not query:
        return

    msg = await message.answer(f"🔎 Ищу: {query}...")

    try:
        # Запускаем блокирующий yt-dlp в отдельном потоке, чтобы не вешать бота
        loop = asyncio.get_running_loop()
        file_path = await loop.run_in_executor(None, download_audio, query)

        # Проверяем, что файл существует и не пустой
        if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
            await msg.edit_text("❌ Не удалось скачать файл. Попробуй другой запрос.")
            return

        # Проверка размера (лимит Telegram для аудио — 50 МБ) [citation:9]
        if os.path.getsize(file_path) > 50 * 1024 * 1024:
            await msg.edit_text("❌ Файл слишком большой (больше 50 МБ). Попробуй найти трек покороче.")
            os.remove(file_path)
            return

        # Отправляем файл как аудио (чтобы был плеер)
        await msg.edit_text("📤 Отправляю...")
        
        # В aiogram 3.x используем FSInputFile для локальных файлов [citation:1][citation:10]
        audio_file = FSInputFile(file_path)
        
        await message.answer_audio(
            audio=audio_file,
            caption=f"🎧 {query}"
        )
        
        # Удаляем файл после отправки, чтобы не забивать диск
        await msg.delete()
        os.remove(file_path)

    except Exception as e:
        print(f"Ошибка: {e}")
        await msg.edit_text("❌ Ошибка при скачивании. Проверь название или попробуй позже.")

async def main():
    await dp.start_polling(bot)

if name == "main":
    asyncio.run(main())
