# keyboards.py
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

def main_keyboard():
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⭐️Заработать робуксы"), KeyboardButton(text="💎Задания")],
            [KeyboardButton(text="🎁Вывести робуксы"), KeyboardButton(text="💰 Бонусы и игры")],
            [KeyboardButton(text="🏆 Топ"), KeyboardButton(text="👤 Профиль")]
        ],
        resize_keyboard=True
    )
    return kb

def share_ref_inline(user_id: int, bot_username: str) -> InlineKeyboardMarkup:
    url = f"https://t.me/{bot_username}?start={user_id}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Отправить ссылку друзьям", url=f"https://t.me/share/url?url={url}")]
    ])
    return kb

def tasks_inline_for_channel(channel_link: str, task_id: int):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔎 Перейти", url=channel_link),
         InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"confirm:{task_id}")],
        [InlineKeyboardButton(text="⏩ Пропустить", callback_data=f"skip:{task_id}")]
    ])
    return kb

def subgram_task_inline(channel_link: str, task_id: int):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔎 Перейти", url=channel_link),
         InlineKeyboardButton(text="✅ Я выполнил", callback_data=f"confirm:{task_id}")],
        [InlineKeyboardButton(text="⏩ Пропустить", callback_data=f"skip:{task_id}")]
    ])
    return kb

def skip_confirm_inline(task_id: int, channel_link: str):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✔️Да, пропустить", callback_data=f"skip_yes:{task_id}")],
        [InlineKeyboardButton(text="❌Отмена", callback_data=f"skip_no:{task_id}")]
    ])
    return kb