from .uz import UZ
from .ru import RU


def t(lang: str) -> dict:
    return RU if lang == "ru" else UZ