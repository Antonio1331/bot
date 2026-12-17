from aiogram import Router, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from config import BASE_SERVICES, CALC_MODULES, fmt_price
from database.db import get_user_lang
from keyboards.inline import calc_type_kb, calc_modules_kb, calc_result_kb
from locales import t

calc_router = Router()
calc_router.callback_query.filter(F.message.chat.type == "private")


@calc_router.callback_query(F.data == "menu:calc")
async def start_calc(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = get_user_lang(call.from_user.id)
    try:
        await call.message.edit_text(t(lang)["calc_choose_type"], reply_markup=calc_type_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()


@calc_router.callback_query(F.data.startswith("calc_type:"))
async def pick_calc_type(call: CallbackQuery, state: FSMContext):
    lang = get_user_lang(call.from_user.id)
    svc_key = call.data.split(":")[1]
    await state.update_data(calc_type=svc_key, calc_modules=[])
    try:
        await call.message.edit_text(
            t(lang)["calc_choose_modules"],
            reply_markup=calc_modules_kb(lang, []),
        )
    except TelegramBadRequest:
        pass
    await call.answer()


@calc_router.callback_query(F.data.startswith("calc_mod:"))
async def toggle_calc_module(call: CallbackQuery, state: FSMContext):
    lang = get_user_lang(call.from_user.id)
    mod_key = call.data.split(":")[1]
    data = await state.get_data()
    selected = list(data.get("calc_modules", []))
    if mod_key in selected:
        selected.remove(mod_key)
    else:
        selected.append(mod_key)
    await state.update_data(calc_modules=selected)
    try:
        await call.message.edit_reply_markup(reply_markup=calc_modules_kb(lang, selected))
    except TelegramBadRequest:
        pass
    await call.answer()


@calc_router.callback_query(F.data == "calc_done")
async def finish_calc(call: CallbackQuery, state: FSMContext):
    lang = get_user_lang(call.from_user.id)
    txt = t(lang)
    data = await state.get_data()
    svc_key = data.get("calc_type", "tg_bot")
    selected = data.get("calc_modules", [])

    base = BASE_SERVICES[svc_key]
    total = base["price"] + sum(CALC_MODULES[m] for m in selected)
    max_total = int(total * 1.2)
    days = base["days_ru"] if lang == "ru" else base["days_uz"]

    if selected:
        modules_lines = "\n".join(f"• {txt['module_names'][m]}" for m in selected)
    else:
        modules_lines = f"• {txt['no_modules']}"

    price_range = f"{fmt_price(total)} – {fmt_price(max_total)} so‘m"
    await state.update_data(
        calc_modules_text=modules_lines,
        calc_price_range=price_range,
        service_type=svc_key,
    )

    result_text = txt["calc_result"].format(
        service=txt["service_names"][svc_key],
        modules=modules_lines,
        min_price=fmt_price(total),
        max_price=fmt_price(max_total),
        days=days,
    )
    try:
        await call.message.edit_text(result_text, reply_markup=calc_result_kb(lang))
    except TelegramBadRequest:
        pass
    await call.answer()