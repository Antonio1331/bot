import html
import random
import uuid

from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from config import GAMES_GROUP_ID
from database.db import get_today_stats, get_sales_top

# /id работает в любом чате (удобно проверять ID группы)
util_router = Router()


@util_router.message(Command("id"))
async def cmd_chat_id(message: Message):
    await message.reply(f"🆔 Chat ID: <code>{message.chat.id}</code>")


# Роутер игр — СТРОГО для группы команды
games_router = Router()
games_router.message.filter(F.chat.id == GAMES_GROUP_ID)
games_router.callback_query.filter(F.message.chat.id == GAMES_GROUP_ID)

HELP_TEXT_UZ = (
    "<b>🍅 LEAD / DIGITAL — Guruh buyruqlari</b>\n\n"
    "🎮 <b>O‘yinlar:</b>\n"
    "• /xo — X/O (1 ga 1, xabarga javob berib yoki ochiq chaqiruv)\n"
    "• /roulette — Rus ruletkasi (6 o‘qli baraban, lobbi bilan)\n"
    "• /truth — «Haqiqat» savoli 🎤\n"
    "• /dare — «Harakat» topshirig‘i 🔥\n\n"
    "📊 <b>Jamoa va arizalar:</b>\n"
    "• /top — Savdo va arizalar reytingi 🥇\n"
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
    "Biror marta <code>git push</code> dan keyin hamma narsa buzilib ketganmi?",
    "Oxirgi marta qachon vazifani «ertaga qilaman» deb 3 kunga cho‘zib yuborgansan?",
    "Jamoaning qaysi a’zosi bilan birga startap qilarding?",
]

DARES_UZ = [
    "Guruhga 5 soniyalik eng quvnoq ovozli xabar yubor!",
    "Navbatdagi yangi arizaga birinchi bo‘lib sen javob berasan!",
    "Keyingi 3 ta xabaringda faqat emoji ishlat!",
    "Jamoaga bitta qiziqarli Reels/kontent g‘oyasi yozib ber.",
    "Hozir ish stoling yoki noutbukingni rasmga olib guruhga tashla!",
    "Jamoaning istalgan bir a’zosiga samimiy maqtov yoz!",
    "Eng oxirgi saqlagan meming yoki rasmingni guruhga tashla!",
    "Guruhdagi bir kishiga «Sen eng zo‘risan» deb alohida yozib qo‘y.",
]

ROULETTE_TASKS_UZ = [
    "Guruhga qisqa ovozli xabar yuborib, hammaga salom ayt!",
    "Navbatdagi kichik vazifa yoki tekshiruvni sen o‘zingga olasan!",
    "Jamoa uchun bitta hazil yoki kulgili voqea yozib ber.",
    "Keyingi 10 daqiqa davomida har bir xabaringni 🍅 bilan tugat!",
    "Guruh xohlagan bitta kichik topshiriqni bajar!",
]

# Состояния игр в памяти
xo_games: dict[str, dict] = {}
roulette_games: dict[str, dict] = {}

WIN_LINES = [
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6),
]


def _user_tag(user) -> str:
    return f"@{user.username}" if user.username else user.full_name


@games_router.message(Command("help"))
async def cmd_group_help(message: Message):
    await message.answer(HELP_TEXT_UZ)


@games_router.message(Command("truth"))
async def cmd_truth(message: Message):
    await message.reply(f"🎤 <b>Haqiqat:</b> {random.choice(TRUTHS_UZ)}")


@games_router.message(Command("dare"))
async def cmd_dare(message: Message):
    await message.reply(f"🔥 <b>Harakat:</b> {random.choice(DARES_UZ)}")


@games_router.message(Command("top"))
async def cmd_sales_top(message: Message):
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
    s = get_today_stats()
    await message.answer(
        "<b>📈 Bugungi statistika</b>\n\n"
        f"• Bugun yangi foydalanuvchilar: <b>{s['new_users']}</b> (jami: {s['total_users']})\n"
        f"• Bugungi arizalar: <b>{s['today_leads']}</b> (jami: {s['total_leads']})\n"
        f"• To‘langan buyurtmalar: <b>{s['won_leads']}</b> ✅"
    )


# ==============================================================================
# X/O (Krestiki-noliki 1 ga 1)
# ==============================================================================

def _xo_kb(game_id: str, g: dict) -> InlineKeyboardMarkup:
    if g["p2_id"] is None:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎮 Qo‘shilish (⭕)", callback_data=f"xo_join:{game_id}")],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"xo_cancel:{game_id}")],
        ])

    symbols = {0: "⬜", 1: "❌", 2: "⭕"}
    rows = []
    for r in range(3):
        row = []
        for c in range(3):
            idx = r * 3 + c
            row.append(InlineKeyboardButton(
                text=symbols[g["board"][idx]],
                callback_data=f"xo_mv:{game_id}:{idx}",
            ))
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _xo_status_text(g: dict) -> str:
    n1 = html.escape(g["p1_name"])
    if g["p2_id"] is None:
        return f"<b>❌⭕ X/O — Ochiq chaqiruv!</b>\n\n❌ {n1} raqib kutyapti..."
    n2 = html.escape(g["p2_name"])
    header = f"<b>❌⭕ X/O</b>\n❌ {n1}  🆚  ⭕ {n2}\n\n"
    if g["winner"] == 1:
        return header + f"🏆 G‘olib: <b>{n1}</b> (❌)!"
    if g["winner"] == 2:
        return header + f"🏆 G‘olib: <b>{n2}</b> (⭕)!"
    if g["winner"] == -1:
        return header + "🤝 <b>Durrang!</b>"
    turn_name = n1 if g["turn"] == 1 else n2
    turn_sym = "❌" if g["turn"] == 1 else "⭕"
    return header + f"Navbat: <b>{turn_name}</b> ({turn_sym})"


def _check_xo_winner(board: list[int]) -> int:
    for a, b, c in WIN_LINES:
        if board[a] != 0 and board[a] == board[b] == board[c]:
            return board[a]
    if 0 not in board:
        return -1
    return 0


@games_router.message(Command("xo"))
async def cmd_xo(message: Message):
    p1 = message.from_user
    p2 = None
    if message.reply_to_message and message.reply_to_message.from_user:
        cand = message.reply_to_message.from_user
        if not cand.is_bot and cand.id != p1.id:
            p2 = cand

    game_id = uuid.uuid4().hex[:6]
    g = {
        "p1_id": p1.id,
        "p1_name": _user_tag(p1),
        "p2_id": p2.id if p2 else None,
        "p2_name": _user_tag(p2) if p2 else None,
        "board": [0] * 9,
        "turn": 1,
        "winner": 0,
    }
    xo_games[game_id] = g
    await message.answer(_xo_status_text(g), reply_markup=_xo_kb(game_id, g))


@games_router.callback_query(F.data.startswith("xo_join:"))
async def cb_xo_join(call: CallbackQuery):
    game_id = call.data.split(":")[1]
    g = xo_games.get(game_id)
    if not g or g["p2_id"] is not None:
        await call.answer("Bu o‘yin allaqachon boshlangan yoki tugagan.", show_alert=False)
        return
    if call.from_user.id == g["p1_id"]:
        await call.answer("O‘zingiz bilan o‘ynay olmaysiz 😄", show_alert=True)
        return

    g["p2_id"] = call.from_user.id
    g["p2_name"] = _user_tag(call.from_user)
    try:
        await call.message.edit_text(_xo_status_text(g), reply_markup=_xo_kb(game_id, g))
    except TelegramBadRequest:
        pass
    await call.answer("O‘yin boshlandi!")


@games_router.callback_query(F.data.startswith("xo_cancel:"))
async def cb_xo_cancel(call: CallbackQuery):
    game_id = call.data.split(":")[1]
    g = xo_games.get(game_id)
    if not g or g["p2_id"] is not None:
        await call.answer("Bekor qilib bo‘lmaydi.", show_alert=False)
        return
    if call.from_user.id != g["p1_id"]:
        await call.answer("Faqat o‘yinni ochgan kishi bekor qilishi mumkin.", show_alert=True)
        return

    xo_games.pop(game_id, None)
    try:
        await call.message.edit_text("❌ X/O o‘yini bekor qilindi.")
    except TelegramBadRequest:
        pass
    await call.answer()


@games_router.callback_query(F.data.startswith("xo_mv:"))
async def cb_xo_move(call: CallbackQuery):
    _, game_id, idx_str = call.data.split(":")
    idx = int(idx_str)
    g = xo_games.get(game_id)
    if not g or g["winner"] != 0:
        await call.answer("Bu o‘yin tugagan. Yangisi: /xo", show_alert=False)
        return

    uid = call.from_user.id
    if uid not in (g["p1_id"], g["p2_id"]):
        await call.answer("Siz bu o‘yinda emassiz!", show_alert=True)
        return

    expected_id = g["p1_id"] if g["turn"] == 1 else g["p2_id"]
    if uid != expected_id:
        await call.answer("Hozir raqibingizning navbati!", show_alert=True)
        return

    if g["board"][idx] != 0:
        await call.answer("Bu katak band!", show_alert=False)
        return

    g["board"][idx] = g["turn"]
    g["winner"] = _check_xo_winner(g["board"])
    if g["winner"] == 0:
        g["turn"] = 2 if g["turn"] == 1 else 1

    try:
        await call.message.edit_text(_xo_status_text(g), reply_markup=_xo_kb(game_id, g))
    except TelegramBadRequest:
        pass
    await call.answer()


# ==============================================================================
# Rus ruletkasi (/roulette) — 6 kamora, 1 patron
# ==============================================================================

def _rl_lobby_kb(game_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="➕ Qo‘shilish", callback_data=f"rl_join:{game_id}"),
            InlineKeyboardButton(text="▶️ Boshlash", callback_data=f"rl_start:{game_id}"),
        ],
        [
            InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"rl_cancel:{game_id}"),
        ],
    ])


def _rl_play_kb(game_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔫 Otish", callback_data=f"rl_shot:{game_id}")],
    ])


def _rl_lobby_text(g: dict) -> str:
    players_list = "\n".join(
        f"{i}. {html.escape(name)}" for i, (_, name) in enumerate(g["players"], 1)
    )
    return (
        "<b>🔫 Rus ruletkasi — Lobbi</b>\n"
        "Barabanda 6 ta kamora, 1 ta o‘q bor.\n\n"
        f"<b>Ishtirokchilar ({len(g['players'])}):</b>\n{players_list}\n\n"
        "Kamida 2 kishi qo‘shilgach, <b>Boshlash</b> tugmasini bosing."
    )


def _rl_play_text(g: dict, last_event: str = "") -> str:
    cur_name = html.escape(g["players"][g["turn_idx"]][1])
    chambers_left = 6 - g["pos"]
    event_block = f"{last_event}\n\n" if last_event else ""
    return (
        f"<b>🔫 Rus ruletkasi</b>\n"
        f"Qolgan kamoralar: <b>{chambers_left}/6</b>\n\n"
        f"{event_block}"
        f"Navbat: <b>{cur_name}</b>"
    )


@games_router.message(Command("roulette"))
async def cmd_roulette(message: Message):
    u = message.from_user
    game_id = uuid.uuid4().hex[:6]
    g = {
        "creator_id": u.id,
        "players": [(u.id, _user_tag(u))],
        "started": False,
        "over": False,
        "bullet": random.randint(0, 5),
        "pos": 0,
        "turn_idx": 0,
    }
    roulette_games[game_id] = g
    await message.answer(_rl_lobby_text(g), reply_markup=_rl_lobby_kb(game_id))


@games_router.callback_query(F.data.startswith("rl_join:"))
async def cb_rl_join(call: CallbackQuery):
    game_id = call.data.split(":")[1]
    g = roulette_games.get(game_id)
    if not g or g["started"] or g["over"]:
        await call.answer("Bu lobbi yopilgan.", show_alert=False)
        return

    uid = call.from_user.id
    if any(p[0] == uid for p in g["players"]):
        await call.answer("Siz allaqachon ro‘yxatdasiz!", show_alert=False)
        return

    g["players"].append((uid, _user_tag(call.from_user)))
    try:
        await call.message.edit_text(_rl_lobby_text(g), reply_markup=_rl_lobby_kb(game_id))
    except TelegramBadRequest:
        pass
    await call.answer("Qo‘shildingiz!")


@games_router.callback_query(F.data.startswith("rl_cancel:"))
async def cb_rl_cancel(call: CallbackQuery):
    game_id = call.data.split(":")[1]
    g = roulette_games.get(game_id)
    if not g or g["started"]:
        await call.answer("Bekor qilib bo‘lmaydi.", show_alert=False)
        return
    if call.from_user.id != g["creator_id"]:
        await call.answer("Faqat o‘yinni ochgan kishi bekor qilishi mumkin.", show_alert=True)
        return

    roulette_games.pop(game_id, None)
    try:
        await call.message.edit_text("❌ Rus ruletkasi bekor qilindi.")
    except TelegramBadRequest:
        pass
    await call.answer()


@games_router.callback_query(F.data.startswith("rl_start:"))
async def cb_rl_start(call: CallbackQuery):
    game_id = call.data.split(":")[1]
    g = roulette_games.get(game_id)
    if not g or g["started"] or g["over"]:
        await call.answer("Bu o‘yin allaqachon boshlangan yoki tugagan.", show_alert=False)
        return
    if len(g["players"]) < 2:
        await call.answer("Boshlash uchun kamida 2 kishi kerak!", show_alert=True)
        return

    random.shuffle(g["players"])
    g["started"] = True
    try:
        await call.message.edit_text(
            _rl_play_text(g, "🔄 Baraban aylantirildi... O‘yin boshlandi!"),
            reply_markup=_rl_play_kb(game_id),
        )
    except TelegramBadRequest:
        pass
    await call.answer("Omad!")


@games_router.callback_query(F.data.startswith("rl_shot:"))
async def cb_rl_shot(call: CallbackQuery):
    game_id = call.data.split(":")[1]
    g = roulette_games.get(game_id)
    if not g or not g["started"] or g["over"]:
        await call.answer("Bu o‘yin tugagan. Yangisi: /roulette", show_alert=False)
        return

    cur_id, cur_name = g["players"][g["turn_idx"]]
    if call.from_user.id != cur_id:
        await call.answer(f"Hozir {cur_name} ning navbati!", show_alert=True)
        return

    safe_name = html.escape(cur_name)
    if g["pos"] == g["bullet"]:
        g["over"] = True
        task = random.choice(ROULETTE_TASKS_UZ)
        text = (
            f"💥 <b>BANG!</b>\n\n"
            f"Bu safar {safe_name} ga «omad kulib boqdi»!\n"
            f"🎯 <b>Jazo / topshiriq:</b> {task}\n\n"
            "Yangi o‘yin: /roulette"
        )
        try:
            await call.message.edit_text(text)
        except TelegramBadRequest:
            pass
        await call.answer("BOOM! 💥", show_alert=False)
        return

    g["pos"] += 1
    g["turn_idx"] = (g["turn_idx"] + 1) % len(g["players"])
    try:
        await call.message.edit_text(
            _rl_play_text(g, f"😮‍💨 <i>Chiq!</i> {safe_name} omon qoldi!"),
            reply_markup=_rl_play_kb(game_id),
        )
    except TelegramBadRequest:
        pass
    await call.answer("Omon qoldingiz!")