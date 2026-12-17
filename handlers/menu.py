from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery

from config import MANAGER_USERNAME, CHANNEL_URL, INSTAGRAM_URL
from database.db import get_user_lang
from keyboards.inline import (
    services_kb,
    service_detail_kb,
    faq_kb,
    back_to_faq_kb,
    back_to_main_kb,
)
from locales import t

menu_router = Router()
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


@menu_router.callback_query(F.data.startswith("faq:"))
async def show_faq_answer(call: CallbackQuery):
    lang = get_user_lang(call.from_user.id)
    key = call.data.split(":")[1]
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