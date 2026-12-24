#!/bin/sh
set -e

# Запускаем PO-token провайдер в фоне
node /opt/bgutil/server/build/main.js --port 4416 &

# Запускаем бота
exec python bot.py
