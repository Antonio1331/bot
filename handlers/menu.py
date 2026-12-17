import html
import logging
from aiogram import Bot, Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import MANAGER_USERNAME, CHANNEL_URL, INSTAGRAM_URL, ORDERS_GROUP_ID
from database.db import get_user_lang
from keyboards.inline import (
    services_kb,
    service_detail_kb,
    faq_kb,
    back_to_faq_kb,
    back_to_main_kb,
    cancel_kb,
    main_menu_kb,
)
from locales import t
from states.forms import SupportForm

menu_router = Router()
menu_router.message.filter(F.chat.type == "private")
menu_router.callback_query.filter(F.message.chat.type == "private")


@menu_router.callback_query(F.data == "menu:services")
async def show_services(call: CallbackQuery):
    lang = get_user_lang(call.from_user.id)
    try:
        await call.message.edit_text(t(lang)["services_title"], reply_markup=services_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()


@menu_router.callback_query(F.data.startswith("svc:"))
async def show_service_detail(call: CallbackQuery):
    lang = get_user_lang(call.from_user.id)
    key = call.data.split(":")[1]
    text = t(lang)["svc_details"].get(key, t(lang)["services_title"])
    try:
        await call.message.edit_text(text, reply_markup=service_detail_kb(lang, key))
    except TelegramBadRequest:
        pass
    await call.answer()


@menu_router.callback_query(F.data == "menu:faq")
async def show_faq(call: CallbackQuery):
    lang = get_user_lang(call.from_user.id)
    try:
        await call.message.edit_text(t(lang)["faq_title"], reply_markup=faq_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()


@menu_router.callback_query(F.data == "faq:support")
async def faq_support_start(call: CallbackQuery, state: FSMContext):
    lang = get_user_lang(call.from_user.id)
    await state.set_state(SupportForm.waiting_question)
    try:
        await call.message.edit_text(
            t(lang)["support_ask"],
            reply_markup=cancel_kb(lang),
        )
    except TelegramBadRequest:
        pass
    await call.answer()


@menu_router.message(SupportForm.waiting_question, F.text)
async def faq_support_send(message: Message, state: FSMContext, bot: Bot):
    lang = get_user_lang(message.from_user.id)
    await state.clear()

    u = message.from_user
    name = html.escape(u.full_name)
    username = f" (@{u.username})" if u.username else ""
    text = (
        f"<b>❓ Yangi savol (FAQ / Support)</b>\n"
        f"━━━━━━━━━━━━━━\n"
        f"👤 <b>Mijoz:</b> <a href='tg://user?id={u.id}'>{name}</a>{username}\n"
        f"🆔 <b>ID:</b> <code>{u.id}</code>\n"
        f"🌐 <b>Til:</b> {lang.upper()}\n\n"
        f"💬 <b>Savol:</b>\n{html.escape(message.text)}"
    )

    reply_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="✉️ Javob yozish",
            callback_data=f"sup_reply:{u.id}",
        )]
    ])

    try:
        await bot.send_message(ORDERS_GROUP_ID, text, reply_markup=reply_kb)
    except Exception:
        logging.exception("Не удалось отправить вопрос поддержки в группу %s", ORDERS_GROUP_ID)

    await message.answer(t(lang)["support_sent"], reply_markup=main_menu_kb(lang))


@menu_router.callback_query(F.data.startswith("faq:"))
async def show_faq_answer(call: CallbackQuery):
    lang = get_user_lang(call.from_user.id)
    key = call.data.split(":")[1]
    if key not in t(lang)["faq_items"]:
        await call.answer()
        return
    question, answer = t(lang)["faq_items"][key]
    try:
        await call.message.edit_text(
            f"<b>{question}</b>\n\n{answer}",
            reply_markup=back_to_faq_kb(lang),
        )
    except TelegramBadRequest:
        pass
    await call.answer()


@menu_router.callback_query(F.data == "menu:contact")
async def show_contacts(call: CallbackQuery):
    lang = get_user_lang(call.from_user.id)
    text = t(lang)["contacts_text"].format(
        manager=MANAGER_USERNAME,
        channel=CHANNEL_URL,
        instagram=INSTAGRAM_URL,
    )
    try:
        await call.message.edit_text(
            text,
            reply_markup=back_to_main_kb(lang),
            disable_web_page_preview=True,
        )
    except TelegramBadRequest:
        pass
    await call.answer()