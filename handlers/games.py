import asyncio
import html
import random
import uuid

from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from config import TEAM_GROUP_ID
from database.db import (
    remember_group_member,
    get_group_members,
    inc_tomato,
    get_tomato_top,
    inc_duel_win,
    get_duel_top,
    get_today_stats,
    get_sales_top,
)

# Вспомогательная команда /id, чтобы легко проверить ID любой группы (- или -100)
util_router = Router()


@util_router.message(Command("id"))
async def cmd_chat_id(message: Message):
    await message.reply(f"🆔 Chat ID: <code>{message.chat.id}</code>")


# Роутер игр — СТРОГО для группы Angry tomatoes
games_router = Router()
games_router.message.filter(F.chat.id == TEAM_GROUP_ID)
games_router.callback_query.filter(F.message.chat.id == TEAM_GROUP_ID)

HELP_TEXT_UZ = (
    "<b>🍅 LEAD / DIGITAL — Guruh buyruqlari</b>\n\n"
    "🎮 <b>O‘yinlar:</b>\n"
    "• /tomato — Daqiqaning eng pishgan pomidorini tanlash 🍅\n"
    "• /top_tomato — Pomidorlar reytingi 🏆\n"
    "• /duel — Xabarga javob berib, kubik dueliga chaqirish 🎲\n"
    "• /top_duel — Duellar reytingi ⚔️\n"
    "• /pick var1 | var2 | var3 — Tasodifiy tanlov (qaror g‘ildiragi) 🎯\n"
    "• /game — «Pomidor yoki Bomba» mini-o‘yini (3×3) 💣\n"
    "• /truth — «Haqiqat» savoli (IT va jamoa haqida) 🎤\n"
    "• /dare — «Harakat» topshirig‘i 🔥\n\n"
    "📊 <b>Jamoa va arizalar:</b>\n"
    "• /who — Navbatdagi vazifaga mas’ulni tasodifiy tanlash 👀\n"
    "• /top — Sotuvlar va arizalar reytingi 🥇\n"
    "• /today — Bugungi bot statistikasi 📈\n"
    "• /id — Guruh ID’sini ko‘rish ℹ️"
)

TRUTHS_UZ = [
    "Qaysi loyiha yoki kod bo‘lagini yozib, keyin o‘zing ham tushunolmay qolgansan?",
    "Agar hozir bitta mijoz senga 10 mln so‘m bersa, birinchi nimaga sarflaysan?",
    "Jamoa ichida kim eng ko‘p ishni oxirgi daqiqaga qoldiradi?",
    "Ish vaqtida eng ko‘p chalg‘itadigan narsang nima?",
    "Eng g‘alati yoki kulgili mijoz so‘roving qanday bo‘lgan?",
    "Qaysi dasturlash tili yoki vositani o‘rganishni doim keyinga surasan?",
    "Biror marta `git push` dan keyin hamma narsa buzilib ketganmi?",
]

DARES_UZ = [
    "Guruhga 5 soniyalik eng quvnoq ovozli xabar yubor!",
    "Navbatdagi yangi arizaga birinchi bo‘lib sen javob berasan!",
    "Keyingi 3 ta xabaringda faqat emoji ishlat!",
    "Jamoaga bitta qiziqarli Reels/kontent g‘oyasi yozib ber.",
    "Hozir ish stoling yoki noutbukingni rasmga olib guruhga tashla!",
    "Jamoaning istalgan bir a’zosiga samimiy maqtov yoz!",
]

# Состояние мини-игры «Pomidor yoki Bomba» (в памяти)
active_mines: dict[str, dict] = {}


def _user_tag(user) -> str:
    return f"@{user.username}" if user.username else user.full_name


def _remember(message: Message):
    u = message.from_user
    if u and not u.is_bot:
        remember_group_member(u.id, _user_tag(u))


def _build_mines_kb(game_id: str, state: dict) -> InlineKeyboardMarkup:
    rows = []
    for r in range(3):
        row = []
        for c in range(3):
            idx = r * 3 + c
            if idx in state["opened"]:
                text = "💥" if idx == state["bomb"] else "🍅"
            elif state["over"] and idx == state["bomb"]:
                text = "💣"
            elif state["over"]:
                text = "🍅"
            else:
                text = "⬜"
            row.append(InlineKeyboardButton(text=text, callback_data=f"gm:{game_id}:{idx}"))
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


@games_router.message(Command("help"))
async def cmd_group_help(message: Message):
    _remember(message)
    await message.answer(HELP_TEXT_UZ)


@games_router.message(Command("tomato"))
async def cmd_tomato(message: Message):
    _remember(message)
    members = get_group_members()
    if not members:
        await message.reply("Hozircha hech kim eslab qolinmagan. Boshqalar ham buyruq yozsin!")
        return
    uid, name = random.choice(members)
    count = inc_tomato(uid, name)
    await message.answer(
        f"🍅 <b>Daqiqaning eng pishgan pomidori:</b> {html.escape(name)}!\n"
        f"Umumiy hisob: <b>{count}</b> marta."
    )


@games_router.message(Command("top_tomato"))
async def cmd_top_tomato(message: Message):
    _remember(message)
    rows = get_tomato_top()
    if not rows:
        await message.reply("Hali hech kim pomidor bo‘lmagan. Boshlash uchun /tomato yozing!")
        return
    lines = [f"{i}. {html.escape(name)} — <b>{cnt}</b> 🍅" for i, (name, cnt) in enumerate(rows, 1)]
    await message.answer("<b>🏆 Pomidorlar reytingi:</b>\n\n" + "\n".join(lines))


@games_router.message(Command("duel"))
async def cmd_duel(message: Message):
    _remember(message)
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await message.reply("Duelga chaqirish uchun raqibingizning xabariga <code>/duel</code> deb javob bering!")
        return

    p1 = message.from_user
    p2 = message.reply_to_message.from_user
    if p2.is_bot:
        await message.reply("Bot bilan duel qilib bo‘lmaydi 😄")
        return
    if p1.id == p2.id:
        await message.reply("O‘zingiz bilan duel qila olmaysiz!")
        return

    n1, n2 = _user_tag(p1), _user_tag(p2)
    remember_group_member(p2.id, n2)

    await message.answer(f"⚔️ <b>Duel boshlandi!</b>\n{html.escape(n1)} 🆚 {html.escape(n2)}")
    d1 = await message.answer_dice(emoji="🎲")
    d2 = await message.answer_dice(emoji="🎲")

    # Ждём завершения анимации кубиков
    await asyncio.sleep(3)

    v1, v2 = d1.dice.value, d2.dice.value
    if v1 > v2:
        wins = inc_duel_win(p1.id, n1)
        result = f"🏆 <b>G‘olib:</b> {html.escape(n1)} ({v1} : {v2})\nJami g‘alabalari: {wins}"
    elif v2 > v1:
        wins = inc_duel_win(p2.id, n2)
        result = f"🏆 <b>G‘olib:</b> {html.escape(n2)} ({v2} : {v1})\nJami g‘alabalari: {wins}"
    else:
        result = f"🤝 <b>Durrang!</b> ({v1} : {v2})"

    await message.answer(result)


@games_router.message(Command("top_duel"))
async def cmd_top_duel(message: Message):
    _remember(message)
    rows = get_duel_top()
    if not rows:
        await message.reply("Hali duel o‘ynalmagan. /duel bilan boshlang!")
        return
    lines = [f"{i}. {html.escape(name)} — <b>{cnt}</b> g‘alaba" for i, (name, cnt) in enumerate(rows, 1)]
    await message.answer("<b>⚔️ Duellar reytingi:</b>\n\n" + "\n".join(lines))


@games_router.message(Command("pick"))
async def cmd_pick(message: Message):
    _remember(message)
    raw = (message.text or "").split(maxsplit=1)
    options = [x.strip() for x in raw[1].split("|") if x.strip()] if len(raw) > 1 else []
    if len(options) < 2:
        await message.reply(
            "Kamida 2 ta variantni <code>|</code> belgisi bilan ajratib yozing.\n"
            "Masalan: <code>/pick lavash | osh | pitsa</code>"
        )
        return
    choice = random.choice(options)
    await message.reply(f"🎯 Mening tanlovim: <b>{html.escape(choice)}</b>")


@games_router.message(Command("game"))
async def cmd_mines(message: Message):
    _remember(message)
    game_id = uuid.uuid4().hex[:6]
    state = {"bomb": random.randint(0, 8), "opened": set(), "over": False}
    active_mines[game_id] = state
    await message.answer(
        "<b>🍅 Pomidor yoki Bomba?</b>\nKataklarni bosib, pomidorlarni toping — <b>bomba</b>ga tushib qolmang!",
        reply_markup=_build_mines_kb(game_id, state),
    )


@games_router.callback_query(F.data.startswith("gm:"))
async def click_mines(call: CallbackQuery):
    _, game_id, idx_str = call.data.split(":")
    idx = int(idx_str)
    state = active_mines.get(game_id)
    if not state or state["over"]:
        await call.answer("Bu o‘yin tugagan! Yangisi uchun /game yozing.", show_alert=False)
        return
    if idx in state["opened"]:
        await call.answer("Bu katak allaqachon ochilgan!")
        return

    player = html.escape(_user_tag(call.from_user))
    remember_group_member(call.from_user.id, _user_tag(call.from_user))
    state["opened"].add(idx)

    if idx == state["bomb"]:
        state["over"] = True
        text = f"💥 <b>BOOM!</b> {player} bombaga tushib qoldi!\nYangi o‘yin: /game"
    elif len(state["opened"]) == 8:
        state["over"] = True
        text = f"🎉 <b>G‘alaba!</b> Barcha pomidorlar topildi! Oxirgi yurish: {player}\nYangi o‘yin: /game"
    else:
        left = 8 - len(state["opened"])
        text = f"🍅 Zo‘r, {player}! Yana <b>{left}</b> ta pomidor qoldi."

    try:
        await call.message.edit_text(text, reply_markup=_build_mines_kb(game_id, state))
    except TelegramBadRequest:
        pass
    await call.answer()


@games_router.message(Command("truth"))
async def cmd_truth(message: Message):
    _remember(message)
    await message.reply(f"🎤 <b>Haqiqat:</b> {random.choice(TRUTHS_UZ)}")


@games_router.message(Command("dare"))
async def cmd_dare(message: Message):
    _remember(message)
    await message.reply(f"🔥 <b>Harakat:</b> {random.choice(DARES_UZ)}")


@games_router.message(Command("who"))
async def cmd_who(message: Message):
    _remember(message)
    members = get_group_members()
    if not members:
        await message.reply("Hozircha ro‘yxat bo‘sh — ishtirokchilar birorta xabar yozsin!")
        return
    _, name = random.choice(members)
    await message.reply(f"👀 Navbatdagi vazifa/arizaga mas’ul: <b>{html.escape(name)}</b>!")


@games_router.message(Command("top"))
async def cmd_sales_top(message: Message):
    _remember(message)
    rows = get_sales_top()
    if not rows:
        await message.reply("Hozircha olingan arizalar yo‘q.")
        return
    lines = [
        f"{i}. {html.escape(name)} — olingan: <b>{taken}</b> | to‘langan: <b>{won}</b> ✅"
        for i, (name, taken, won) in enumerate(rows, 1)
    ]
    await message.answer("<b>🥇 Jamoa savdo reytingi:</b>\n\n" + "\n".join(lines))


@games_router.message(Command("today"))
async def cmd_today(message: Message):
    _remember(message)
    s = get_today_stats()
    await message.answer(
        "<b>📈 Bugungi statistika</b>\n\n"
        f"• Bugun yangi foydalanuvchilar: <b>{s['new_users']}</b> (jami: {s['total_users']})\n"
        f"• Bugungi arizalar: <b>{s['today_leads']}</b> (jami: {s['total_leads']})\n"
        f"• To‘langan buyurtmalar: <b>{s['won_leads']}</b> ✅"
    )


# Запоминаем всех активных участников группы (если отключён Privacy Mode / бот админ)
@games_router.message(F.from_user & ~F.text.startswith("/"))
async def passive_remember(message: Message):
    _remember(message)