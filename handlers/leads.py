import html
from aiogram import Bot, Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove

from config import ORDERS_GROUP_ID
from database.db import (
    get_user_lang,
    create_lead,
    set_lead_admin_msg,
    get_lead,
    update_lead_status,
    remember_group_member,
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

# Админ-колбэки для карточек заявок работают ТОЛЬКО в группе заказов
lead_admin_router = Router()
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