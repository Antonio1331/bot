import asyncio
import csv
import html
import io
import logging
from aiogram import Bot, Router, F
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import ADMIN_IDS, GAMES_GROUP_ID, ORDERS_GROUP_ID
from database.db import (
    get_admin_dashboard,
    get_all_leads_for_export,
    get_lead,
    get_leads_by_category,
    get_leads_count,
    get_users_for_broadcast,
)
from handlers.leads import format_admin_card
from keyboards.inline import lead_admin_kb
from locales import t

admin_router = Router()
admin_router.message.filter(F.chat.type == "private", F.from_user.id.in_(ADMIN_IDS))
admin_router.callback_query.filter(F.message.chat.type == "private", F.from_user.id.in_(ADMIN_IDS))

PAGE_SIZE = 8


class AdminStates(StatesGroup):
    waiting_search_id = State()
    waiting_reply_text = State()
    waiting_broadcast_text = State()


def _admin_home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistika", callback_data="adm:stats")],
        [
            InlineKeyboardButton(text="⏳ Kutilayotgan", callback_data="adm:orders:pending:0"),
            InlineKeyboardButton(text="✅ Yakunlangan", callback_data="adm:orders:finished:0"),
        ],
        [InlineKeyboardButton(text="🔎 ID bo‘yicha qidirish", callback_data="adm:search")],
        [
            InlineKeyboardButton(text="📣 Rassilka", callback_data="adm:broadcast"),
            InlineKeyboardButton(text="📥 CSV eksport", callback_data="adm:export"),
        ],
        [InlineKeyboardButton(text="⚙️ Tizim / Guruhlar", callback_data="adm:system")],
    ])


def _back_home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Admin menyu", callback_data="adm:home")]
    ])


def _orders_list_kb(category: str, page: int, total: int, leads: list[dict]) -> InlineKeyboardMarkup:
    icons = {"new": "🆕", "in_progress": "👀", "negotiation": "💬", "won": "✅", "lost": "❌"}
    rows = []
    for lead in leads:
        icon = icons.get(lead["status"], "📌")
        svc = t("uz")["service_names"].get(lead["service_type"], lead["service_type"])
        label = f"{icon} #{lead['id']} — {svc} ({lead['budget']})"
        if len(label) > 55:
            label = label[:52] + "..."
        rows.append([InlineKeyboardButton(
            text=label,
            callback_data=f"adm:view:{lead['id']}:{category}:{page}",
        )])

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"adm:orders:{category}:{page - 1}"))
    if (page + 1) * PAGE_SIZE < total:
        nav.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"adm:orders:{category}:{page + 1}"))
    if nav:
        rows.append(nav)

    rows.append([InlineKeyboardButton(text="🔙 Admin menyu", callback_data="adm:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _show_lead_card(target: Message | CallbackQuery, lead_id: int, back_cb: str = "adm:home"):
    lead = get_lead(lead_id)
    if not lead:
        text = f"Ariza #{lead_id} topilmadi."
        if isinstance(target, CallbackQuery):
            await target.answer(text, show_alert=True)
        else:
            await target.answer(text, reply_markup=_back_home_kb())
        return

    client_display = f"<a href='tg://user?id={lead['user_id']}'>Mijoz #{lead['user_id']}</a>"
    card_text = format_admin_card(lead, client_display)

    kb = lead_admin_kb(lead_id)
    kb.inline_keyboard.append([
        InlineKeyboardButton(text="✉️ Mijozga javob yozish", callback_data=f"adm:reply:{lead_id}")
    ])
    kb.inline_keyboard.append([
        InlineKeyboardButton(text="⬅️ Orqaga", callback_data=back_cb)
    ])

    if isinstance(target, CallbackQuery):
        try:
            await target.message.edit_text(card_text, reply_markup=kb)
        except TelegramBadRequest:
            pass
        await target.answer()
    else:
        await target.answer(card_text, reply_markup=kb)


# ---------- Главное меню ----------

@admin_router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "<b>🛠 LEAD DIGITAL — Admin panel</b>\n\nKerakli bo‘limni tanlang:",
        reply_markup=_admin_home_kb(),
    )


@admin_router.callback_query(F.data == "adm:home")
async def cb_admin_home(call: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await call.message.edit_text(
            "<b>🛠 LEAD DIGITAL — Admin panel</b>\n\nKerakli bo‘limni tanlang:",
            reply_markup=_admin_home_kb(),
        )
    except TelegramBadRequest:
        pass
    await call.answer()


# ---------- 1. Статистика ----------

@admin_router.callback_query(F.data == "adm:stats")
async def cb_admin_stats(call: CallbackQuery):
    s = get_admin_dashboard()
    text = (
        "<b>📊 Bot statistikasi</b>\n\n"
        f"👥 <b>Foydalanuvchilar:</b>\n"
        f"• Jami: <b>{s['total_users']}</b>\n"
        f"• Bugun: <b>{s['today_users']}</b>\n"
        f"• Oxirgi 7 kun: <b>{s['week_users']}</b>\n\n"
        f"📋 <b>Arizalar:</b>\n"
        f"• Jami: <b>{s['total_leads']}</b> (bugun: <b>{s['today_leads']}</b>)\n"
        f"• ⏳ Kutilayotgan: <b>{s['pending_leads']}</b>\n"
        f"• ✅ To‘langan (won): <b>{s['won_leads']}</b>\n"
        f"• ❌ Rad etilgan (lost): <b>{s['lost_leads']}</b>\n\n"
        f"🎯 <b>Konversiya (ariza / user):</b> <b>{s['conversion']}%</b>"
    )
    try:
        await call.message.edit_text(text, reply_markup=_back_home_kb())
    except TelegramBadRequest:
        pass
    await call.answer()


# ---------- 2. Заказы, поиск и ответ клиенту ----------

@admin_router.callback_query(F.data.startswith("adm:orders:"))
async def cb_admin_orders(call: CallbackQuery):
    _, _, category, page_str = call.data.split(":")
    page = int(page_str)
    total = get_leads_count(category)
    leads = get_leads_by_category(category, limit=PAGE_SIZE, offset=page * PAGE_SIZE)

    title = "⏳ <b>Kutilayotgan arizalar</b>" if category == "pending" else "✅ <b>Yakunlangan arizalar</b>"
    if not leads:
        text = f"{title}\n\nHozircha bu bo‘limda arizalar yo‘q."
    else:
        text = f"{title} (jami: <b>{total}</b>)\nBatafsil ko‘rish uchun tanlang:"

    try:
        await call.message.edit_text(text, reply_markup=_orders_list_kb(category, page, total, leads))
    except TelegramBadRequest:
        pass
    await call.answer()


@admin_router.callback_query(F.data.startswith("adm:view:"))
async def cb_admin_view_lead(call: CallbackQuery):
    _, _, lead_id_str, category, page_str = call.data.split(":")
    await _show_lead_card(call, int(lead_id_str), back_cb=f"adm:orders:{category}:{page_str}")


@admin_router.callback_query(F.data == "adm:search")
async def cb_admin_search(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_search_id)
    try:
        await call.message.edit_text(
            "🔎 Qidirmoqchi bo‘lgan ariza raqamini (ID) yuboring (masalan: <code>12</code>):",
            reply_markup=_back_home_kb(),
        )
    except TelegramBadRequest:
        pass
    await call.answer()


@admin_router.message(AdminStates.waiting_search_id, F.text)
async def msg_admin_search(message: Message, state: FSMContext):
    raw = message.text.strip().lstrip("#")
    if not raw.isdigit():
        await message.answer("Faqat raqam kiriting (masalan: <code>5</code>).", reply_markup=_back_home_kb())
        return
    await state.clear()
    await _show_lead_card(message, int(raw))


@admin_router.callback_query(F.data.startswith("adm:reply:"))
async def cb_admin_reply(call: CallbackQuery, state: FSMContext):
    lead_id = int(call.data.split(":")[2])
    lead = get_lead(lead_id)
    if not lead:
        await call.answer("Ariza topilmadi.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_reply_text)
    await state.update_data(reply_lead_id=lead_id, reply_user_id=lead["user_id"])
    await call.message.answer(
        f"✉️ <b>Ariza #{lead_id}</b> mijoziga yuboriladigan xabarni yozing:",
        reply_markup=_back_home_kb(),
    )
    await call.answer()


@admin_router.message(AdminStates.waiting_reply_text, F.text)
async def msg_admin_reply(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    lead_id = data["reply_lead_id"]
    target_uid = data["reply_user_id"]
    await state.clear()

    reply_text = f"<b>LEAD / DIGITAL (Ariza #{lead_id}):</b>\n\n{html.escape(message.text)}"
    try:
        await bot.send_message(target_uid, reply_text)
        await message.answer(f"✅ Xabar mijozga (#{lead_id}) yuborildi!", reply_markup=_back_home_kb())
    except TelegramForbiddenError:
        await message.answer("❌ Mijoz botni bloklagan.", reply_markup=_back_home_kb())
    except Exception as e:
        await message.answer(f"❌ Yuborishda xatolik: <code>{e}</code>", reply_markup=_back_home_kb())


# ---------- 3. Рассылка (/broadcast) ----------

@admin_router.callback_query(F.data == "adm:broadcast")
@admin_router.message(Command("broadcast"))
async def cb_admin_broadcast(event: CallbackQuery | Message, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Hammaga (UZ + RU)", callback_data="adm:bc_lang:all")],
        [
            InlineKeyboardButton(text="🇺🇿 Faqat UZ", callback_data="adm:bc_lang:uz"),
            InlineKeyboardButton(text="🇷🇺 Faqat RU", callback_data="adm:bc_lang:ru"),
        ],
        [InlineKeyboardButton(text="🔙 Admin menyu", callback_data="adm:home")],
    ])
    text = "<b>📣 Rassilka</b>\n\nQaysi auditoriyaga xabar yuboramiz?"
    if isinstance(event, CallbackQuery):
        try:
            await event.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            pass
        await event.answer()
    else:
        await event.answer(text, reply_markup=kb)


@admin_router.callback_query(F.data.startswith("adm:bc_lang:"))
async def cb_admin_bc_lang(call: CallbackQuery, state: FSMContext):
    lang = call.data.split(":")[2]
    users_count = len(get_users_for_broadcast(lang))
    await state.set_state(AdminStates.waiting_broadcast_text)
    await state.update_data(bc_lang=lang)
    try:
        await call.message.edit_text(
            f"Auditoriya: <b>{lang.upper()}</b> (<b>{users_count}</b> ta foydalanuvchi).\n\n"
            "Endi yuboriladigan postni (matn yoki rasm/video bilan) shu yerga tashlang:",
            reply_markup=_back_home_kb(),
        )
    except TelegramBadRequest:
        pass
    await call.answer()


@admin_router.message(AdminStates.waiting_broadcast_text)
async def msg_admin_broadcast_preview(message: Message, state: FSMContext):
    data = await state.get_data()
    lang = data.get("bc_lang", "all")
    user_ids = get_users_for_broadcast(lang)

    if not user_ids:
        await state.clear()
        await message.answer(
            "Bu auditoriyada foydalanuvchilar topilmadi (0 ta).",
            reply_markup=_back_home_kb(),
        )
        return

    await state.update_data(
        bc_chat_id=message.chat.id,
        bc_message_id=message.message_id,
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Yuborish", callback_data="adm:bc_confirm"),
            InlineKeyboardButton(text="Bekor qilish", callback_data="adm:home"),
        ]
    ])
    await message.answer(
        f"Rassilka tayyor.\nAuditoriya: <b>{lang.upper()}</b> (<b>{len(user_ids)}</b> ta)\n\n"
        "Yuqoridagi xabar barcha foydalanuvchilarga yuborilsinmi?",
        reply_markup=kb,
    )


@admin_router.callback_query(F.data == "adm:bc_confirm")
async def cb_admin_broadcast_send(call: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    lang = data.get("bc_lang", "all")
    src_chat_id = data.get("bc_chat_id")
    src_msg_id = data.get("bc_message_id")
    await state.clear()

    if not src_chat_id or not src_msg_id:
        await call.answer("Xabar topilmadi, qaytadan urinib ko‘ring.", show_alert=True)
        return

    user_ids = get_users_for_broadcast(lang)
    progress_msg = await call.message.edit_text(f"Rassilka boshlandi... (0/{len(user_ids)})")
    sent = 0
    failed = 0

    for idx, uid in enumerate(user_ids, 1):
        try:
            await bot.copy_message(
                chat_id=uid,
                from_chat_id=src_chat_id,
                message_id=src_msg_id,
            )
            sent += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            try:
                await bot.copy_message(
                    chat_id=uid,
                    from_chat_id=src_chat_id,
                    message_id=src_msg_id,
                )
                sent += 1
            except Exception:
                failed += 1
        except (TelegramForbiddenError, TelegramBadRequest) as e:
            failed += 1
            logging.info("Broadcast skip uid=%s: %s", uid, e)
        except Exception:
            failed += 1
            logging.exception("Broadcast error uid=%s", uid)

        if idx % 20 == 0 or idx == len(user_ids):
            try:
                await progress_msg.edit_text(
                    f"Jarayonda: <b>{idx}/{len(user_ids)}</b>\n"
                    f"Yetkazildi: <b>{sent}</b> | Xatolik: <b>{failed}</b>"
                )
            except TelegramBadRequest:
                pass
        await asyncio.sleep(0.05)

    await progress_msg.edit_text(
        f"<b>Rassilka yakunlandi</b>\n\n"
        f"Jami: <b>{len(user_ids)}</b>\n"
        f"Yetkazildi: <b>{sent}</b>\n"
        f"Yetkazilmadi: <b>{failed}</b>",
        reply_markup=_back_home_kb(),
    )
    await call.answer()

# ---------- 4. Экспорт CSV ----------

@admin_router.callback_query(F.data == "adm:export")
async def cb_admin_export(call: CallbackQuery):
    leads = get_all_leads_for_export()
    if not leads:
        await call.answer("Eksport qilish uchun arizalar yo‘q.", show_alert=True)
        return

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(leads[0].keys()))
    writer.writeheader()
    writer.writerows(leads)

    data = output.getvalue().encode("utf-8-sig")
    file = BufferedInputFile(data, filename="lead_digital_orders.csv")
    await call.message.answer_document(file, caption=f"📥 Barcha arizalar (jami: {len(leads)})")
    await call.answer("Fayl tayyor!")


# ---------- 5. Управление админами и проверка группы ----------

@admin_router.callback_query(F.data == "adm:system")
async def cb_admin_system(call: CallbackQuery):
    admins_text = "\n".join(f"• <code>{aid}</code>" for aid in ADMIN_IDS) or "Bo‘sh"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧪 Buyurtma guruhini tekshirish", callback_data="adm:test_orders_grp")],
        [InlineKeyboardButton(text="🔙 Admin menyu", callback_data="adm:home")],
    ])
    text = (
        "<b>⚙️ Tizim sozlamalari</b>\n\n"
        f"<b>Adminlar ({len(ADMIN_IDS)}):</b>\n{admins_text}\n\n"
        f"<b>ORDERS_GROUP_ID:</b> <code>{ORDERS_GROUP_ID}</code>\n"
        f"<b>GAMES_GROUP_ID:</b> <code>{GAMES_GROUP_ID}</code>"
    )
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        pass
    await call.answer()


@admin_router.callback_query(F.data == "adm:test_orders_grp")
async def cb_admin_test_group(call: CallbackQuery, bot: Bot):
    try:
        await bot.send_message(
            ORDERS_GROUP_ID,
            "✅ <b>Test xabar:</b> LEAD DIGITAL bot buyurtmalar guruhiga muvaffaqiyatli ulandi!",
        )
        await call.answer("Test xabar guruhga yuborildi!", show_alert=True)
    except Exception as e:
        await call.answer(f"Xatolik: {e}", show_alert=True)