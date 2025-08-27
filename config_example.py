# config.py
# Настройки - обязательно замените на свои значения
BOT_TOKEN = "PUT_YOUR_BOT_TOKEN_HERE"
ADMIN_ID = 1259882558
DB_PATH = "bot.db"

# API ключи (если есть) - можно оставить пустыми (''), тогда код использует fallback
SUBGRAM_API_KEY = ""
FLYER_KEY = ""

# Параметры
MIN_WITHDRAW = 130    # минимальный вывод (в льдах)
REF_BONUS = 2.0       # реферальный бонус (льды)
FLYER_REWARD_ON_OP = 4.0  # награда при прохождении Flyer OP

# Тайминги
TASK_TIMEOUT_SECONDS = 300  # 5 минут
SKIP_COOLDOWN_DAYS = 3