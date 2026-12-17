from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from config import BASE_SERVICES, fmt_price
from locales import t


def lang_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🇺🇿 O‘zbekcha", callback_data="lang:uz"),
            InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru"),
        ]
    ])


def main_menu_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=txt["btn_services"], callback_data="menu:services"),
            InlineKeyboardButton(text=txt["btn_calc"], callback_data="menu:calc"),
        ],
        [
            InlineKeyboardButton(text=txt["btn_order"], callback_data="menu:order"),
            InlineKeyboardButton(text=txt["btn_faq"], callback_data="menu:faq"),
        ],
        [
            InlineKeyboardButton(text=txt["btn_contact"], callback_data="menu:contact"),
        ],
        [
            InlineKeyboardButton(text=txt["btn_change_lang"], callback_data="menu:lang"),
        ],
    ])


def services_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=txt["svc_tg_bot"], callback_data="svc:tg_bot")],
        [InlineKeyboardButton(text=txt["svc_website"], callback_data="svc:website")],
        [InlineKeyboardButton(text=txt["svc_auto"], callback_data="svc:auto")],
        [InlineKeyboardButton(text=txt["btn_back"], callback_data="menu:main")],
    ])


def service_detail_kb(lang: str, svc_key: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=txt["btn_order_this"], callback_data=f"order_svc:{svc_key}")],
        [InlineKeyboardButton(text=txt["btn_back"], callback_data="menu:services")],
    ])


def calc_type_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    kb = InlineKeyboardBuilder()
    for key, info in BASE_SERVICES.items():
        price_str = fmt_price(info["price"])
        kb.row(InlineKeyboardButton(
            text=f"{txt['service_names'][key]} — {price_str} so‘m",
            callback_data=f"calc_type:{key}",
        ))
    kb.row(InlineKeyboardButton(text=txt["btn_back"], callback_data="menu:main"))
    return kb.as_markup()


def calc_modules_kb(lang: str, selected: list[str]) -> InlineKeyboardMarkup:
    txt = t(lang)
    kb = InlineKeyboardBuilder()
    for key, label in txt["module_names"].items():
        prefix = "✅ " if key in selected else "▫️ "
        kb.row(InlineKeyboardButton(text=prefix + label, callback_data=f"calc_mod:{key}"))
    kb.row(InlineKeyboardButton(text=txt["btn_calc_done"], callback_data="calc_done"))
    kb.row(InlineKeyboardButton(text=txt["btn_back"], callback_data="menu:calc"))
    return kb.as_markup()


def calc_result_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=txt["btn_calc_order"], callback_data="lead_from_calc")],
        [InlineKeyboardButton(text=txt["btn_back"], callback_data="menu:calc")],
    ])


def lead_service_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    kb = InlineKeyboardBuilder()
    for key in ("tg_bot", "website", "combo", "auto", "other"):
        kb.row(InlineKeyboardButton(text=txt["service_names"][key], callback_data=f"lead_svc:{key}"))
    kb.row(InlineKeyboardButton(text=txt["btn_cancel"], callback_data="lead_cancel"))
    return kb.as_markup()


def lead_budget_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    kb = InlineKeyboardBuilder()
    for i, label in enumerate(txt["budgets"]):
        kb.row(InlineKeyboardButton(text=label, callback_data=f"lead_bgt:{i}"))
    kb.row(InlineKeyboardButton(text=txt["btn_cancel"], callback_data="lead_cancel"))
    return kb.as_markup()


def cancel_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=txt["btn_cancel"], callback_data="lead_cancel")]
    ])


def faq_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    kb = InlineKeyboardBuilder()
    for key, (question, _) in txt["faq_items"].items():
        kb.row(InlineKeyboardButton(text=question, callback_data=f"faq:{key}"))
    kb.row(InlineKeyboardButton(text=txt["btn_faq_support"], callback_data="faq:support"))
    kb.row(InlineKeyboardButton(text=txt["btn_back"], callback_data="menu:main"))

    return kb.as_markup()


def back_to_faq_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=txt["btn_back"], callback_data="menu:faq")]
    ])


def back_to_main_kb(lang: str) -> InlineKeyboardMarkup:
    txt = t(lang)
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=txt["btn_back"], callback_data="menu:main")]
    ])


def lead_admin_kb(lead_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="👀 Qabul qilish", callback_data=f"lead_st:{lead_id}:in_progress"),
            InlineKeyboardButton(text="💬 Muzokarada", callback_data=f"lead_st:{lead_id}:negotiation"),
        ],
        [
            InlineKeyboardButton(text="✅ To‘landi", callback_data=f"lead_st:{lead_id}:won"),
            InlineKeyboardButton(text="❌ Rad etdi", callback_data=f"lead_st:{lead_id}:lost"),
        ],
    ])