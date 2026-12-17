from aiogram.fsm.state import State, StatesGroup


class LeadForm(StatesGroup):
    service = State()
    description = State()
    budget = State()
    contact = State()

class SupportForm(StatesGroup):
    waiting_question = State()