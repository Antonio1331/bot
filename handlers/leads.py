import html
from aiogram import Bot, Router, F
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import State, StatesGroup

from aiogram.filters import Command

from config import ORDERS_GROUP_ID, ADMIN_IDS
from database.db import (
    get_user_lang,
    create_lead,
    set_lead_admin_msg,
    get_lead,
    update_lead_status,
    remember_group_member,
    get_leads_by_category,
    get_leads_count
)
from keyboards.inline import (
    lead_service_kb,
    lead_budget_kb,
    cancel_kb,
    main_menu_kb,
    lead_admin_kb,
)
from keyboards.reply import phone_kb
from locales import t
from states.forms import LeadForm

leads_router = Router()
leads_router.message.filter(F.chat.type == "private")
leads_router.callback_query.filter(F.message.chat.type == "private")

lead_admin_router = Router()
lead_admin_router.message.filter(F.chat.id == ORDERS_GROUP_ID)
lead_admin_router.callback_query.filter(F.message.chat.id == ORDERS_GROUP_ID)

STATUS_LABELS_UZ = {
    "new": "🆕 Yangi",
    "in_progress": "👀 Jarayonda",
    "negotiation": "💬 Muzokarada",
    "won": "✅ To‘landi",
    "lost": "❌ Rad etdi",
}


def format_admin_card(lead: dict, client_display: str) -> str:
    svc_name = t("uz")["service_names"].get(lead["service_type"], lead["service_type"])
    status_label = STATUS_LABELS_UZ.get(lead["status"], lead["status"])
    assigned = f"\n👤 <b>Mas’ul:</b> {html.escape(lead['assigned_name'])}" if lead.get("assigned_name") else ""
    modules_block = f"\n🧩 <b>Modullar:</b>\n{html.escape(lead['modules_text'])}" if lead.get("modules_text") else ""
    est_block = f"\n🧮 <b>Kalkulyator:</b> {html.escape(lead['estimated_price'])}" if lead.get("estimated_price") else ""

    return (
        f"<b>{status_label} | Ariza #{lead['id']}</b>\n"
        f"━━━━━━━━━━━━━━\n"
        f"👥 <b>Mijoz:</b> {client_display}\n"
        f"📞 <b>Kontakt:</b> {html.escape(lead['contact'])}\n"
        f"📌 <b>Xizmat:</b> {html.escape(svc_name)}{modules_block}{est_block}\n"
        f"💵 <b>Byudjet:</b> {html.escape(lead['budget'])}\n"
        f"📝 <b>Vazifa:</b> {html.escape(lead['description'])}{assigned}"
    )


@leads_router.callback_query(F.data == "lead_cancel")
@leads_router.message(LeadForm.contact, F.text.in_({"❌ Bekor qilish", "❌ Отмена"}))
async def cancel_lead(event: Message | CallbackQuery, state: FSMContext):
    user_id = event.from_user.id
    lang = get_user_lang(user_id)
    await state.clear()
    if isinstance(event, CallbackQuery):
        try:
            await event.message.edit_text(t(lang)["lead_cancelled"], reply_markup=main_menu_kb(lang))
        except TelegramBadRequest:
            pass
        await event.answer()
    else:
        await event.answer(t(lang)["lead_cancelled"], reply_markup=ReplyKeyboardRemove())
        await event.answer(t(lang)["main_menu"], reply_markup=main_menu_kb(lang))


@leads_router.callback_query(F.data == "menu:order")
async def start_lead(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = get_user_lang(call.from_user.id)
    await state.set_state(LeadForm.service)
    try:
        await call.message.edit_text(t(lang)["lead_choose_service"], reply_markup=lead_service_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()


@leads_router.callback_query(F.data.startswith("order_svc:"))
async def start_lead_with_service(call: CallbackQuery, state: FSMContext):
    svc_key = call.data.split(":")[1]
    await state.clear()
    await state.update_data(service_type=svc_key)
    await state.set_state(LeadForm.description)
    lang = get_user_lang(call.from_user.id)
    try:
        await call.message.edit_text(t(lang)["lead_ask_desc"], reply_markup=cancel_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()


@leads_router.callback_query(F.data == "lead_from_calc")
async def start_lead_from_calc(call: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data.get("service_type"):
        await state.update_data(service_type="tg_bot")
    await state.set_state(LeadForm.description)
    lang = get_user_lang(call.from_user.id)
    try:
        await call.message.edit_text(t(lang)["lead_ask_desc"], reply_markup=cancel_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()


@leads_router.callback_query(LeadForm.service, F.data.startswith("lead_svc:"))
async def lead_pick_service(call: CallbackQuery, state: FSMContext):
    svc_key = call.data.split(":")[1]
    await state.update_data(service_type=svc_key)
    await state.set_state(LeadForm.description)
    lang = get_user_lang(call.from_user.id)
    try:
        await call.message.edit_text(t(lang)["lead_ask_desc"], reply_markup=cancel_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()


@leads_router.message(LeadForm.description, F.text)
async def lead_get_description(message: Message, state: FSMContext):
    await state.update_data(description=message.text.strip())
    data = await state.get_data()
    lang = get_user_lang(message.from_user.id)

    # Если цена уже посчитана в калькуляторе — сразу спрашиваем контакт
    if data.get("calc_price_range"):
        await state.update_data(budget=data["calc_price_range"])
        await state.set_state(LeadForm.contact)
        await message.answer(t(lang)["lead_ask_contact"], reply_markup=phone_kb(lang))
    else:
        await state.set_state(LeadForm.budget)
        await message.answer(t(lang)["lead_ask_budget"], reply_markup=lead_budget_kb(lang))


@leads_router.callback_query(LeadForm.budget, F.data.startswith("lead_bgt:"))
async def lead_pick_budget(call: CallbackQuery, state: FSMContext):
    idx = int(call.data.split(":")[1])
    lang = get_user_lang(call.from_user.id)
    budget_label = t(lang)["budgets"][idx]
    await state.update_data(budget=budget_label)
    await state.set_state(LeadForm.contact)
    await call.message.answer(t(lang)["lead_ask_contact"], reply_markup=phone_kb(lang))
    await call.answer()


@leads_router.message(LeadForm.contact)
async def lead_get_contact(message: Message, state: FSMContext, bot: Bot):
    lang = get_user_lang(message.from_user.id)
    if message.contact:
        contact = message.contact.phone_number
    elif message.text and message.text.strip():
        contact = message.text.strip()
    else:
        await message.answer(t(lang)["lead_bad_contact"], reply_markup=phone_kb(lang))
        return

    data = await state.get_data()
    lead_id = create_lead(
        user_id=message.from_user.id,
        service_type=data.get("service_type", "other"),
        modules_text=data.get("calc_modules_text", ""),
        estimated_price=data.get("calc_price_range", ""),
        description=data.get("description", "-"),
        budget=data.get("budget", "-"),
        contact=contact,
    )
    await state.clear()

    await message.answer(
        t(lang)["lead_done"].format(lead_id=lead_id),
        reply_markup=ReplyKeyboardRemove(),
    )
    await message.answer(t(lang)["main_menu"], reply_markup=main_menu_kb(lang))

    # Отправляем карточку в группу заказов (на узбекском)
    lead = get_lead(lead_id)
    u = message.from_user
    name = html.escape(u.full_name)
    client_display = f"<a href='tg://user?id={u.id}'>{name}</a>" + (f" (@{u.username})" if u.username else "")
    card_text = format_admin_card(lead, client_display)

    try:
        sent = await bot.send_message(
            chat_id=ORDERS_GROUP_ID,
            text=card_text,
            reply_markup=lead_admin_kb(lead_id),
        )
        set_lead_admin_msg(lead_id, sent.message_id)
    except Exception as e:
        print(f"[ERROR] Не удалось отправить заявку в группу {ORDERS_GROUP_ID}: {e}")


@lead_admin_router.callback_query(F.data.startswith("lead_st:"))
async def change_lead_status(call: CallbackQuery, bot: Bot):
    _, lead_id_str, new_status = call.data.split(":")
    lead_id = int(lead_id_str)
    lead = get_lead(lead_id)
    if not lead:
        await call.answer("Ariza topilmadi.", show_alert=True)
        return

    u = call.from_user
    manager_tag = f"@{u.username}" if u.username else u.full_name
    remember_group_member(u.id, manager_tag)

    if new_status == "in_progress":
        if lead["assigned_id"] and lead["assigned_id"] != u.id:
            await call.answer(f"Bu ariza allaqachon {lead['assigned_name']} da!", show_alert=True)
            return
        update_lead_status(lead_id, new_status, assigned_id=u.id, assigned_name=manager_tag)
        # Уведомляем клиента на его языке
        client_lang = get_user_lang(lead["user_id"])
        try:
            await bot.send_message(
                lead["user_id"],
                t(client_lang)["lead_taken_client"].format(
                    lead_id=lead_id, manager=html.escape(manager_tag)
                ),
            )
        except Exception:
            pass
    else:
        update_lead_status(lead_id, new_status)

    updated = get_lead(lead_id)
    client_display = f"<a href='tg://user?id={updated['user_id']}'>Mijoz #{updated['user_id']}</a>"
    new_text = format_admin_card(updated, client_display)

    try:
        await call.message.edit_text(new_text, reply_markup=lead_admin_kb(lead_id))
    except TelegramBadRequest:
        pass

    if new_status == "won":
        await call.message.answer(
            f"🔥 <b>Yangi muvaffaqiyatli bitim!</b>\n"
            f"Ariza #{lead_id} to‘landi! Barakalla, {html.escape(manager_tag)}!"
        )
    await call.answer(f"Status yangilandi: {STATUS_LABELS_UZ[new_status]}")

# ==============================================================================
# Админ-панель заказов (/orders) — группа заказов или личка админа
# ==============================================================================

ORDERS_PAGE_SIZE = 8


def _is_orders_admin(chat_id: int, user_id: int) -> bool:
    return chat_id == ORDERS_GROUP_ID or user_id in ADMIN_IDS


def _orders_categories_kb() -> InlineKeyboardMarkup:
    pending_cnt = get_leads_count("pending")
    finished_cnt = get_leads_count("finished")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"⏳ Kutilayotgan ({pending_cnt})",
            callback_data="orders_cat:pending:0",
        )],
        [InlineKeyboardButton(
            text=f"✅ Yakunlangan ({finished_cnt})",
            callback_data="orders_cat:finished:0",
        )],
    ])


def _orders_list_kb(category: str, page: int, total: int, leads: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    status_icons = {
        "new": "🆕",
        "in_progress": "👀",
        "negotiation": "💬",
        "won": "✅",
        "lost": "❌",
    }
    for lead in leads:
        icon = status_icons.get(lead["status"], "📌")
        svc_short = t("uz")["service_names"].get(lead["service_type"], lead["service_type"])
        btn_text = f"{icon} #{lead['id']} — {svc_short} ({lead['budget']})"
        if len(btn_text) > 55:
            btn_text = btn_text[:52] + "..."
        rows.append([InlineKeyboardButton(
            text=btn_text,
            callback_data=f"orders_view:{lead['id']}:{category}:{page}",
        )])

    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(
            text="⬅️ Oldingi",
            callback_data=f"orders_cat:{category}:{page - 1}",
        ))
    if (page + 1) * ORDERS_PAGE_SIZE < total:
        nav_row.append(InlineKeyboardButton(
            text="Keyingi ➡️",
            callback_data=f"orders_cat:{category}:{page + 1}",
        ))
    if nav_row:
        rows.append(nav_row)

    rows.append([InlineKeyboardButton(text="🔙 Bo‘limlar", callback_data="orders_home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@lead_admin_router.message(Command("orders"))
async def cmd_orders_group(message: Message):
    await message.answer(
        "<b>📋 Buyurtmalar boshqaruvi</b>\nKerakli bo‘limni tanlang:",
        reply_markup=_orders_categories_kb(),
    )


@leads_router.message(Command("orders"))
async def cmd_orders_private(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    await message.answer(
        "<b>📋 Buyurtmalar boshqaruvi</b>\nKerakli bo‘limni tanlang:",
        reply_markup=_orders_categories_kb(),
    )


@lead_admin_router.callback_query(F.data == "orders_home")
@leads_router.callback_query(F.data == "orders_home")
async def cb_orders_home(call: CallbackQuery):
    if not _is_orders_admin(call.message.chat.id, call.from_user.id):
        await call.answer("Ruxsat yo‘q.", show_alert=True)
        return
    try:
        await call.message.edit_text(
            "<b>📋 Buyurtmalar boshqaruvi</b>\nKerakli bo‘limni tanlang:",
            reply_markup=_orders_categories_kb(),
        )
    except TelegramBadRequest:
        pass
    await call.answer()


@lead_admin_router.callback_query(F.data.startswith("orders_cat:"))
@leads_router.callback_query(F.data.startswith("orders_cat:"))
async def cb_orders_list(call: CallbackQuery):
    if not _is_orders_admin(call.message.chat.id, call.from_user.id):
        await call.answer("Ruxsat yo‘q.", show_alert=True)
        return

    _, category, page_str = call.data.split(":")
    page = int(page_str)
    offset = page * ORDERS_PAGE_SIZE
    total = get_leads_count(category)
    leads = get_leads_by_category(category, limit=ORDERS_PAGE_SIZE, offset=offset)

    title = "⏳ <b>Kutilayotgan arizalar</b>" if category == "pending" else "✅ <b>Yakunlangan arizalar</b>"
    if not leads:
        text = f"{title}\n\nHozircha bu bo‘limda arizalar yo‘q."
    else:
        text = f"{title} (jami: <b>{total}</b>)\nBatafsil ko‘rish uchun arizani tanlang:"

    try:
        await call.message.edit_text(text, reply_markup=_orders_list_kb(category, page, total, leads))
    except TelegramBadRequest:
        pass
    await call.answer()


@lead_admin_router.callback_query(F.data.startswith("orders_view:"))
@leads_router.callback_query(F.data.startswith("orders_view:"))
async def cb_orders_view(call: CallbackQuery):
    if not _is_orders_admin(call.message.chat.id, call.from_user.id):
        await call.answer("Ruxsat yo‘q.", show_alert=True)
        return

    _, lead_id_str, category, page_str = call.data.split(":")
    lead_id = int(lead_id_str)
    lead = get_lead(lead_id)
    if not lead:
        await call.answer("Ariza topilmadi.", show_alert=True)
        return

    client_display = f"<a href='tg://user?id={lead['user_id']}'>Mijoz #{lead['user_id']}</a>"
    card_text = format_admin_card(lead, client_display)

    kb = lead_admin_kb(lead_id)
    kb.inline_keyboard.append([
        InlineKeyboardButton(
            text="⬅️ Ro‘yxatga qaytish",
            callback_data=f"orders_cat:{category}:{page_str}",
        )
    ])

    try:
        await call.message.edit_text(card_text, reply_markup=kb)
    except TelegramBadRequest:
        pass
    await call.answer()

class GroupSupportState(StatesGroup):
    waiting_reply = State()


@lead_admin_router.callback_query(F.data.startswith("sup_reply:"))
async def sup_reply_start(call: CallbackQuery, state: FSMContext):
    target_user_id = int(call.data.split(":")[1])
    await state.set_state(GroupSupportState.waiting_reply)
    await state.update_data(
        sup_target_id=target_user_id,
        sup_card_msg_id=call.message.message_id,
        sup_card_text=call.message.html_text or call.message.text or "",
    )
    await call.message.reply(
        f"✍️ <b>Mijoz #{target_user_id}</b> uchun javob matnini shu yerga yozing.\n"
        f"Bekor qilish uchun: <code>/cancel</code>"
    )
    await call.answer()


@lead_admin_router.message(GroupSupportState.waiting_reply, F.text == "/cancel")
async def sup_reply_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.reply("❌ Javob yozish bekor qilindi.")


@lead_admin_router.message(GroupSupportState.waiting_reply, F.text)
async def sup_reply_send(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    target_user_id = data.get("sup_target_id")
    card_msg_id = data.get("sup_card_msg_id")
    card_text = data.get("sup_card_text", "")
    await state.clear()

    if not target_user_id:
        return

    client_lang = get_user_lang(target_user_id)
    header = "<b>LEAD / DIGITAL — Qo‘llab-quvvatlash:</b>" if client_lang == "uz" else "<b>LEAD / DIGITAL — Поддержка:</b>"
    manager_name = f"@{message.from_user.username}" if message.from_user.username else message.from_user.full_name

    try:
        await bot.send_message(
            target_user_id,
            f"{header}\n\n{html.escape(message.text)}",
        )
        await message.reply(f"✅ Javob mijozga (#{target_user_id}) yuborildi!")

        # Обновляем исходную карточку вопроса, чтобы команда видела, что уже ответили
        if card_msg_id:
            try:
                await bot.edit_message_text(
                    chat_id=ORDERS_GROUP_ID,
                    message_id=card_msg_id,
                    text=(
                        f"{card_text}\n\n"
                        f"━━━━━━━━━━━━━━\n"
                        f"✅ <b>Javob berildi</b> ({html.escape(manager_name)}):\n"
                        f"<i>{html.escape(message.text)}</i>"
                    ),
                    reply_markup=None,
                )
            except TelegramBadRequest:
                pass
    except TelegramForbiddenError:
        await message.reply("❌ Mijoz botni bloklagan — xabar yetkazilmadi.")
    except Exception as e:
        await message.reply(f"❌ Yuborishda xatolik: <code>{e}</code>")