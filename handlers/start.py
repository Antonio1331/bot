from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery

from config import MANAGER_USERNAME
from database.db import upsert_user, set_user_lang, get_user_lang
from keyboards.inline import lang_kb, main_menu_kb
from locales import t

start_router = Router()
start_router.message.filter(F.chat.type == "private")
start_router.callback_query.filter(F.message.chat.type == "private")


@start_router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    u = message.from_user
    upsert_user(u.id, u.full_name, u.username, source=command.args)
    await message.answer(t("uz")["welcome_lang"], reply_markup=lang_kb())


@start_router.message(Command("help"))
async def cmd_private_help(message: Message):
    lang = get_user_lang(message.from_user.id)
    await message.answer(t(lang)["private_help"].format(manager=MANAGER_USERNAME))


@start_router.callback_query(F.data.startswith("lang:"))
async def choose_lang(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = call.data.split(":")[1]
    set_user_lang(call.from_user.id, lang)
    try:
        await call.message.edit_text(t(lang)["main_menu"], reply_markup=main_menu_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()


@start_router.callback_query(F.data == "menu:lang")
async def open_lang(call: CallbackQuery):
    try:
        await call.message.edit_text(t("uz")["welcome_lang"], reply_markup=lang_kb())
    except TelegramBadRequest:
        pass
    await call.answer()


@start_router.callback_query(F.data == "menu:main")
async def open_main(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = get_user_lang(call.from_user.id)
    try:
        await call.message.edit_text(t(lang)["main_menu"], reply_markup=main_menu_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()