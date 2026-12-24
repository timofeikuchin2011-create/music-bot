FROM python:3.11-slim

# FFmpeg, git и официальный Node.js 22 (нужен для PO-token провайдера и JS-задач)
RUN apt-get update && apt-get install -y ffmpeg curl git && \
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash - && \
    apt-get install -y nodejs && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Собираем сервер bgutil PO-token провайдера
RUN git clone --single-branch --branch 2.0.2 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git /opt/bgutil && \
    cd /opt/bgutil/server && npm ci && npx tsc

COPY . .

# Запускаем провайдер в фоне, затем бота
CMD ["sh", "-c", "node /opt/bgutil/server/build/main.js --port 4416 & python bot.py"
