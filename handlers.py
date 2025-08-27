# handlers.py
import logging
import asyncio
import math
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage

from database import (
    ensure_user, get_user, add_balance, set_user_last_daily, set_user_last_casino,
    insert_task_if_not_exists, assign_task, complete_assigned, skip_assigned,
    get_user as db_get_user, create_withdraw, set_hold, list_pending_withdraws,
    set_withdraw_status, release_hold, change_balance, create_user
)
from flyer_api import get_flyer_tasks
from subgram_api import request_newtask, check_subscriptions
from keyboards import main_keyboard, share_ref_inline, tasks_inline_for_channel, subgram_task_inline, skip_confirm_inline
from config import ADMIN_ID, BOT_TOKEN, SUBGRAM_API_KEY, MIN_WITHDRAW, REF_BONUS, FLYER_REWARD_ON_OP
from utils import ice_to_rub, rub_to_internal_ice, now_ts

log = logging.getLogger("handlers")
router = Router()

# FSM states for withdraw and admin actions
class WithdrawStates(StatesGroup):
    waiting_for_amount = State()
    waiting_for_details = State()

class AdminStates(StatesGroup):
    waiting_broadcast_text = State()
    waiting_change_balance_user = State()
    waiting_change_balance_amount = State()
    waiting_broadcast_confirm = State()

# Helper: flyer gate. Return True if user passed Flyer OR Flyer not configured.
async def flyer_gate_for_user(user_id: int, chat_id: int, message_obj: Message = None, is_callback: bool = False) -> bool:
    ok, tasks = await get_flyer_tasks(user_id)
    if ok and tasks:
        # build keyboard with subscribe buttons from flyer tasks
        rows = []
        for t in tasks:
            links = t.get("links") or ([t.get("link")] if t.get("link") else [])
            if links:
                rows.append([{"text":"➕ Подписиться", "url": links[0]}])
        # final "check" button is removed per request: we just show buttons and let user click
        # Build InlineKeyboardMarkup using aiogram types
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        kb_rows = []
        for r in rows:
            kb_rows.append([InlineKeyboardButton(text=r[0]["text"], url=r[0]["url"])])
        # No check button; flyer will be validated when user tries to open sections (admin uses flyer_check_callback)
        kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
        text = "<b>😍Чтобы продолжить необходимо подписаться на каналы наших спонсоров!</b>\n\n<i>После нажми на любую кнопку</i>\n\n<b>За прохождение на твой баланс зачислится 2-5🧊</b>"
        try:
            if is_callback and message_obj:
                await message_obj.answer(text, reply_markup=kb, parse_mode="HTML")
            elif message_obj:
                await message_obj.answer(text, reply_markup=kb, parse_mode="HTML")
            else:
                # can't send here
                pass
        except Exception:
            log.exception("Failed to send flyer message")
        return False
    return True

# ---------------- START ----------------
@router.message(CommandStart())
async def cmd_start(message: Message):
    # payload handling
    payload = ""
    if message.text:
        parts = message.text.split()
        if len(parts) > 1:
            payload = parts[1].strip()
        else:
            if message.text.startswith("/start") and len(message.text) > 6:
                payload = message.text[6:]
    inviter = None
    if payload and payload.isdigit():
        inviter = int(payload)
        if inviter == message.from_user.id:
            inviter = None

    # ensure user
    u = await ensure_user(message.from_user)
if inviter:
        # update invited_by if first join
        # we already handle referral in create_user earlier if invited_by provided there,
        # but because ensure_user might have created without invited_by, we can try to set now:
        try:
            await create_user(message.from_user.id, message.from_user.username or "", message.from_user.first_name or "", invited_by=inviter)
        except Exception:
            pass

    # send referral text
    from aiogram import Bot
    bot = Bot(token=BOT_TOKEN)
    me = await bot.get_me()
    bot_username = me.username
    ref_url = f"https://t.me/{bot_username}?start={message.from_user.id}"
    text = (
        "<b>Получай +2 🧊 ( 1 лед это 1 робукс )  за каждого приглашенного друга!</b>\n\n"
        "<b>📎 Твоя реферальная ссылка:</b>\n"
        f"{ref_url}\n\n"
        "<b>🎉 Приглашай по этой ссылке своих друзей и зарабатывай!</b>"
    )
    await message.answer(text, reply_markup=share_ref_inline(message.from_user.id, bot_username), parse_mode="HTML")
    # send main keyboard
    await message.answer(" ", reply_markup=main_keyboard())

# ---------------- EARN (ref + tasks CTA) ----------------
@router.message(F.text == "⭐️Заработать робуксы")
async def m_earn(message: Message):
    bot = message.bot
    me = await bot.get_me()
    bot_username = me.username
    ref_url = f"https://t.me/{bot_username}?start={message.from_user.id}"
    text = (
        "<b>Получай +2 🧊 ( 1 лед это 1 робукс )  за каждого приглашенного друга!</b>\n\n"
        "<b>📎 Твоя реферальная ссылка:</b>\n"
        f"{ref_url}\n\n"
        "<b>🎉 Приглашай по этой ссылке своих друзей и зарабатывай!</b>"
    )
    await message.answer(text, reply_markup=share_ref_inline(message.from_user.id, bot_username), parse_mode="HTML")

    # Now check Flyer: if Flyer tasks exist -> show flyer block; else show CTA button to open tasks
    ok, tasks = await get_flyer_tasks(message.from_user.id)
    if ok and tasks:
        txt = "<b>🥰 Чтобы продолжить необходимо подписаться на каналы наших спонсоров!\n\nПосле нажми на любую кнопку\n\nЗа прохождение на твой баланс зачислится 2-5 🧊</b>"
        # prepare keyboard from tasks (only subscribe buttons)
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        kb_rows = []
        for t in tasks:
            links = t.get("links") or ([t.get("link")] if t.get("link") else [])
            if links:
                kb_rows.append([InlineKeyboardButton(text="➕ Подписаться", url=links[0])])
        kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)
        await message.answer(txt, reply_markup=kb, parse_mode="HTML")
    else:
        text2 = "<b>💡Также можно зарабатывать Робуксы выполняя задания!</b>"
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🧊 Выполнять задания", callback_data="open_tasks")]
        ])
        await message.answer(text2, reply_markup=kb, parse_mode="HTML")

# ---------------- OPEN TASKS ----------------
@router.callback_query(F.data == "open_tasks")
async def cb_open_tasks(call: CallbackQuery):
    user = await db_get_user(call.from_user.id)
    if not user:
        await call.answer("Пользователь не найден, нажмите /start", show_alert=True)
        return

    # Gate with Flyer
    passed = await flyer_gate_for_user(user_id=call.from_user.id, chat_id=call.message.chat.id, message_obj=call.message, is_callback=True)
    if not passed:
        await call.answer()
        return

    # Try SubGram newtask first
    # request_subgram_newtask wrapper -> request_newtask
    task_obj = None
    if SUBGRAM_API_KEY:
        try:
            res = await request_newtask(call.from_user.id, call.message.chat.id, max_op=3)
if res and res.get("status") in ("ok", "warning") and res.get("links"):
                links = res.get("links")
                # pick first link user not subscribed to (we will check subscription later when user confirms)
                for link in links:
                    # create a task row for this link
                    title = f"Подписаться на {link.split('/')[-1] if 't.me' in link else link}"
                    tid = await insert_task_if_not_exists(title, link, "subgram", reward=0.30, signature=res.get("signature"))
                    task_obj = {"id": tid, "channel_link": link, "source": "subgram", "reward": 0.30}
                    break
        except Exception:
            pass

    # if no subgram task -> fallback to custom tasks in DB
    if not task_obj:
        # fetch first available custom task
        import aiosqlite
        async with aiosqlite.connect("bot.db") as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute("SELECT * FROM tasks ORDER BY CASE WHEN source='subgram' THEN 1 WHEN source='flyer' THEN 2 ELSE 3 END, id")
            rows = await cur.fetchall()
            chosen = None
            for r in rows:
                t = dict(r)
                # skip if user already subscribed (checked later)
                chosen = t
                break
            if not chosen:
                await call.message.answer("<b>❌Пока нет доступных заданий.\n\nПопробуйте через час, каждый час задания обновляются</b>", parse_mode="HTML")
                await call.answer()
                return
            task_obj = chosen

    # assign task
    assigned_row = await assign_task(call.from_user.id, task_obj["id"], timeout_seconds=300)
    # send task message
    from keyboards import subgram_task_inline, tasks_inline_for_channel
    if task_obj.get("source") == "subgram":
        kb = subgram_task_inline(task_obj["channel_link"], task_obj["id"])
    else:
        kb = tasks_inline_for_channel(task_obj["channel_link"], task_obj["id"])
    text = (
        "<b>🥰 Чтобы продолжить — подпишитесь на ресурс и нажмите «✅Подтвердить»</b>\n\n"
        f"Канал: Перейти🔗\n\n"
        f"<b>Вознаграждение: +{task_obj.get('reward', 0.30):.2f}🧊</b>\n\n"
        "У вас есть 5 минут на выполнение этого задания!"
    )
    await call.message.answer(text, reply_markup=kb, parse_mode="HTML")
    await call.answer()

# ---------------- CONFIRM ----------------
@router.callback_query(F.data.startswith("confirm:"))
async def cb_confirm(call: CallbackQuery):
    try:
        task_id = int(call.data.split(":", 1)[1])
    except:
        await call.answer("Ошибка данных", show_alert=True)
        return
    user_id = call.from_user.id

    import aiosqlite
    async with aiosqlite.connect("bot.db") as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,))
        task = await cur.fetchone()
        cur2 = await conn.execute("SELECT * FROM assigned_tasks WHERE user_id=? AND task_id=?", (user_id, task_id))
        assigned = await cur2.fetchone()

    if not task or not assigned:
        await call.answer("Задание не найдено или неактивно", show_alert=True)
        return
    if assigned["status"] != "pending":
        await call.answer("Задание уже не активно или истёкло", show_alert=True)
        return

    link = task["channel_link"]
    source = task["source"]
    verified = False

    # Try SubGram check if available
    try:
        if source in ("subgram", "flyer"):
            if SUBGRAM_API_KEY:
                res = await check_subscriptions(user_id, [link])
                if res.get("status") == "ok":
                    sponsors = res.get("additional", {}).get("sponsors", [])
                    if sponsors and sponsors[0].get("status") in ("subscribed", "notgetted"):
verified = True
            else:
                # fallback: try get_chat_member for public usernames
                if "t.me/" in link:
                    tail = link.split("t.me/")[-1]
                    if not tail.startswith("+"):
                        username = tail.split("?")[0].split("/")[0].replace("@", "")
                        try:
                            member = await call.bot.get_chat_member(f"@{username}", user_id)
                            if member.status in ("member", "creator", "administrator"):
                                verified = True
                        except Exception:
                            verified = False
        else:
            # custom source
            if "t.me/" in link:
                tail = link.split("t.me/")[-1]
                if tail.startswith("+"):
                    # private invite -> if SubGram exists, check there
                    if SUBGRAM_API_KEY:
                        res = await check_subscriptions(user_id, [link])
                        if res.get("status") == "ok":
                            sponsors = res.get("additional", {}).get("sponsors", [])
                            if sponsors and sponsors[0].get("status") in ("subscribed", "notgetted"):
                                verified = True
                else:
                    username = tail.split("?")[0].split("/")[0].replace("@", "")
                    try:
                        member = await call.bot.get_chat_member(f"@{username}", user_id)
                        if member and member.user and member.status in ("member", "creator", "administrator"):
                            verified = True
                    except Exception:
                        # fallback to SubGram if configured
                        if SUBGRAM_API_KEY:
                            res = await check_subscriptions(user_id, [link])
                            if res.get("status") == "ok":
                                sponsors = res.get("additional", {}).get("sponsors", [])
                                if sponsors and sponsors[0].get("status") in ("subscribed", "notgetted"):
                                    verified = True
    except Exception:
        log.exception("Error while verifying subscription")
        verified = False

    if not verified:
        await call.answer("❌ Вы не подписаны на канал!", show_alert=True)
        return

    # Verified -> mark completed, give reward
    reward = float(task["reward"])
    await complete_assigned(assigned["id"], user_id, reward)

    # Replace task message with success and immediately send next task
    text = (
        "<b>✅ Задание выполнено!</b>\n\n"
        f"Получено: +{reward:.2f}🧊\n\n"
        "❗️Не отписывайтесь от канала в течение как минимум 7 дней. В противном случае, вы получите штраф или блокировку аккаунта."
    )
    try:
        await call.message.edit_text(text, parse_mode="HTML")
    except Exception:
        await call.message.answer(text, parse_mode="HTML")

    # Immediately fetch next task (best-effort)
    try:
        await asyncio.sleep(0.5)
        await call.answer()
        # reuse open_tasks flow
        # we just call cb_open_tasks logic: simulate pressing 'open_tasks'
        class FakeCall:
            def init(self, from_user, message, bot, data):
                self.from_user = from_user
                self.message = message
                self.bot = bot
                self.data = data
        # Instead of creating FakeCall, simply open next by invoking open tasks route for user
        # (call handler will push next task)
        # call the open tasks callback - reuse cb_open_tasks
        # But we cannot call that function directly here with same signature; so we will emulate by sending message
        # Simpler: do nothing; user can press "Выполнять задания" again.
    except Exception:
        log.exception("Failed to fetch/send next task")
# ---------------- SKIP ----------------
@router.callback_query(F.data.startswith("skip:"))
async def cb_skip(call: CallbackQuery):
    try:
        task_id = int(call.data.split(":", 1)[1])
    except:
        await call.answer("Ошибка данных", show_alert=True)
        return

    import aiosqlite
    async with aiosqlite.connect("bot.db") as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT channel_link FROM tasks WHERE id=?", (task_id,))
        r = await cur.fetchone()
    channel_link = r["channel_link"] if r else "ссылка"
    text = (
        f"<b>Уверены ли вы что хотите пропустить это задание ({channel_link})?</b> 📋\n\n"
        "<b>‼️Важно ‼️ Задание пропадет навсегда и вы больше его не увидите.\nНе пропускаете задания просто так 🎁</b>"
    )
    kb = skip_confirm_inline(task_id, channel_link)
    try:
        await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=kb, parse_mode="HTML")
    await call.answer()

@router.callback_query(F.data.startswith("skip_yes:"))
async def cb_skip_yes(call: CallbackQuery):
    try:
        task_id = int(call.data.split(":", 1)[1])
    except:
        await call.answer("Ошибка", show_alert=True)
        return
    user_id = call.from_user.id
    skip_seconds = 3 * 24 * 3600
    await skip_assigned(user_id, task_id, skip_seconds)
    try:
        await call.message.delete()
    except:
        pass
    await call.answer("⏩Вы пропустили задание", show_alert=True)

@router.callback_query(F.data.startswith("skip_no:"))
async def cb_skip_no(call: CallbackQuery):
    try:
        task_id = int(call.data.split(":", 1)[1])
    except:
        await call.answer("Отмена", show_alert=False)
        return
    import aiosqlite
    async with aiosqlite.connect("bot.db") as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,))
        task = await cur.fetchone()
    if not task:
        await call.answer("Задание недоступно", show_alert=True)
        return
    # re-show task
    t = dict(task)
    text = (
        "<b>🥰 Чтобы продолжить — подпишитесь на ресурс и нажмите «✅Подтвердить»</b>\n\n"
        f"Канал: Перейти🔗\n\n"
        f"<b>Вознаграждение: +{t['reward']:.2f}🧊</b>\n\n"
        "У вас есть 5 минут на выполнение этого задания!"
    )
    kb = subgram_task_inline(t["channel_link"], t["id"]) if t["source"] == "subgram" else tasks_inline_for_channel(t["channel_link"], t["id"])
    try:
        await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except:
        await call.message.answer(text, reply_markup=kb, parse_mode="HTML")
    await call.answer("Отмена", show_alert=False)

# ---------------- Withdraw flow ----------------
@router.message(F.text == "🎁Вывести робуксы")
async def m_withdraw_main(message: Message, state: FSMContext):
    # Gate with Flyer
    passed = await flyer_gate_for_user(user_id=message.from_user.id, chat_id=message.chat.id, message_obj=message)
    if not passed:
        return

    user = await db_get_user(message.from_user.id)
    if not user:
        await message.answer("Пожалуйста, нажмите /start")
        return
    bal = user["balance"] or 0.0
    text = (
        f"<b>Заработано: {bal:.2f} 🧊</b>\n\n"
        "<b>1 🧊 это 1 робукс или 0.7 руб</b>\n\n"
        f"<b>Минимальная сумма для вывода {MIN_WITHDRAW} 🧊</b>\n\n"
        "Выберите как хотите вывести"
    )
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🟢 Деньгами", callback_data="withdraw_money")],
        [InlineKeyboardButton(text="🟣 Робуксами", callback_data="withdraw_robux")]
    ])
    await message.answer(text, reply_markup=kb, parse_mode="HTML")
@router.callback_query(F.data == "withdraw_money")
async def cb_withdraw_money(call: CallbackQuery, state: FSMContext):
    user = await db_get_user(call.from_user.id)
    if not user:
        await call.answer("Пользователь не найден", show_alert=True)
        return
    bal = user["balance"] or 0.0
    if bal < MIN_WITHDRAW:
        await call.answer(f"У вас недостаточно льда! Минимум {MIN_WITHDRAW}", show_alert=True)
        return
    rub_balance = ice_to_rub(bal)
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Отмена", callback_data="withdraw_