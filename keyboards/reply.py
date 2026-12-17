from aiogram.types import ReplyKeyboardMarkup, KeyboardButton
from locales import t


def phone_kb(lang: str) -> ReplyKeyboardMarkup:
    txt = t(lang)
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=txt["btn_send_phone"], request_contact=True)],
            [KeyboardButton(text=txt["btn_cancel"])],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )