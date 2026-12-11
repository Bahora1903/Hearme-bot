# TinglaBot — Telegram Media Downloader & Shazam Bot

Модульный Telegram-бот на **Python 3.11+**, **aiogram 3.x**, **aiohttp** и **SQLite (`aiosqlite`)**.

## Возможности
- **Загрузка медиа по ссылкам** (ЛС и группы):
  - **Instagram** — посты, Reels, IGTV, карусели + аудио
  - **TikTok** — видео без водяного знака + аудио
  - **YouTube** — видео и Shorts + аудио
  - **Snapchat** — видео без водяного знака + аудио
  - **Likee** — видео без водяного знака + аудио
  - **Pinterest** — видео и изображения без водяных знаков
  - **Threads** — видео и изображения + аудио
- **Функция Шазама** (`/shazam`, отправка медиа в ЛС или поиск текстом):
  - распознавание по голосовому сообщению, аудио, видео и кружку (`video_note`);
  - поиск по названию песни, имени исполнителя и фрагменту текста;
  - получение текста песни (lyrics) и сохранение в плейлист.
- **Команды бота:**
  - `/start` — приветствие и быстрая навигация
  - `/round` — конвертация видео в круглое видеосообщение (`ffmpeg` 1:1 ≤ 60 сек)
  - `/top` — чарт **TOP Popular Songs**
  - `/new` — чарт **NEW Popular Songs**
  - `/settings` — язык (`RU / UZ / EN`), качество видео, авто-аудио, уведомления
  - `/plus` — подписка **Plus** (Telegram Stars `XTR` или тестовый режим)
  - `/gift` — дарение **Plus** другому пользователю (по `@username`, ID, пересланному сообщению или подарочной ссылке)
  - `/my` — личный музыкальный плейлист
  - `/playlist` — личный видео-плейлист

## Установка и запуск

### 1. Виртуальное окружение (`venv`) и зависимости
**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Linux / macOS:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Проверка `ffmpeg`
Для `/round`, извлечения аудио и обрезки фрагментов для Shazam необходим `ffmpeg`:
```bash
ffmpeg -version
```
Если не установлен:
- **Windows:** `winget install Gyan.FFmpeg` (затем перезапустите терминал) или укажите путь к `ffmpeg.exe` / `ffprobe.exe` в `.env` (`FFMPEG_PATH`, `FFPROBE_PATH`).
- **Ubuntu/Debian:** `sudo apt update && sudo apt install -y ffmpeg`
- **macOS:** `brew install ffmpeg`

### 3. Настройка `@BotFather` и `.env`
1. Создайте бота через `@BotFather` и получите `BOT_TOKEN`.
2. Чтобы бот автоматически видел ссылки в **группах**, отключите Privacy Mode:
   `@BotFather` → `/mybots` → выберите бота → `Bot Settings` → `Group Privacy` → `Turn off`.
3. Скопируйте конфигурацию:
   ```bash
   cp .env.example .env
   ```
   (в PowerShell: `Copy-Item .env.example .env`) и впишите `BOT_TOKEN` и `BOT_USERNAME`.

### 4. Запуск в режиме `polling`
В `.env` оставьте `RUN_MODE=polling` и выполните:
```bash
python main.py
```

### 5. Запуск в режиме `webhook` (локальный туннель `ngrok` / `localhost.run`)
1. Поднимите локальный HTTPS-туннель к порту `8080`:
   - `ngrok http 8080`
   - или `ssh -R 80:localhost:8080 nokey@localhost.run`
2. В `.env` задайте:
   ```env
   RUN_MODE=webhook
   WEBHOOK_BASE_URL=https://<ваш-туннель>
   WEBHOOK_PATH=/webhook
   WEBHOOK_SECRET=my_secret_token
   WEBHOOK_PORT=8080
   ```
3. Запустите:
   ```bash
   python main.py
   ```

## Тесты
```bash
pytest -v
```
