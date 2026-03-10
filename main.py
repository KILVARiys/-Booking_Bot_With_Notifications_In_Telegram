import asyncio
import logging
from datetime import datetime, date, time, timedelta
import json
from typing import Any, Dict, Optional, Callable, Awaitable

from aiogram import Bot, Dispatcher, types, F, BaseMiddleware
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.base import BaseStorage, StorageKey
from aiogram.types import TelegramObject, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.triggers.date import DateTrigger
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, create_engine, Column, String, Integer, Text, DateTime
from sqlalchemy.orm import sessionmaker, declarative_base

from db import (
    init_db, get_free_slots, create_appointment, 
    get_appointments_for_reminder, mark_reminder_sent,
    AsyncSessionLocal, SYNC_DB_URL, ASYNC_DB_URL, 
    Appointment, DB_USER, DB_PASS, DB_HOST, DB_PORT, DB_NAME
)

TOKEN = "TOKEN"

class BookingStates(StatesGroup):
    choosing_service = State()
    choosing_date = State()
    choosing_time = State()
    confirming = State()

class DbSessionMiddleware(BaseMiddleware):
    def __init__(self, session_pool):
        self.session_pool = session_pool

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        async with self.session_pool() as session:
            data['session'] = session
            return await handler(event, data)

# STORAGE MYSQL
FSMBase = declarative_base()

class FSMState(FSMBase):
    __tablename__ = 'aiogram_fsm_states'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(255), nullable=False, index=True)
    chat_id = Column(String(255), nullable=False, index=True)
    thread_id = Column(String(255), default="")
    state = Column(Text, nullable=True)
    data = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)

# Синхронный движок для MySQL FSM
fsm_engine = create_engine(
    f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4",
    echo=True
)

# Создаем таблицу для FSM
FSMBase.metadata.create_all(fsm_engine)

# Сессия для работы с FSM
FSMSession = sessionmaker(bind=fsm_engine)

class MySQLStorage(BaseStorage):
    """Кастомное хранилище для FSM на MySQL"""
    
    def __init__(self, session_maker):
        self.session_maker = session_maker

    async def set_state(self, key: StorageKey, state: str = None) -> None:
        """Установить состояние"""
        def _set_state():
            with self.session_maker() as session:
                fsm_state = session.query(FSMState).filter_by(
                    user_id=str(key.user_id),
                    chat_id=str(key.chat_id),
                    thread_id=str(key.thread_id or "")
                ).first()
                
                if fsm_state:
                    fsm_state.state = state
                else:
                    fsm_state = FSMState(
                        user_id=str(key.user_id),
                        chat_id=str(key.chat_id),
                        thread_id=str(key.thread_id or ""),
                        state=state
                    )
                    session.add(fsm_state)
                session.commit()
        
        await asyncio.get_event_loop().run_in_executor(None, _set_state)

    async def get_state(self, key: StorageKey) -> Optional[str]:
        """Получить состояние"""
        def _get_state():
            with self.session_maker() as session:
                fsm_state = session.query(FSMState).filter_by(
                    user_id=str(key.user_id),
                    chat_id=str(key.chat_id),
                    thread_id=str(key.thread_id or "")
                ).first()
                return fsm_state.state if fsm_state else None
        
        return await asyncio.get_event_loop().run_in_executor(None, _get_state)

    async def set_data(self, key: StorageKey, data: Dict[str, Any]) -> None:
        """Установить данные"""
        def _set_data():
            with self.session_maker() as session:
                fsm_state = session.query(FSMState).filter_by(
                    user_id=str(key.user_id),
                    chat_id=str(key.chat_id),
                    thread_id=str(key.thread_id or "")
                ).first()
                
                json_data = json.dumps(data, default=str)
                
                if fsm_state:
                    fsm_state.data = json_data
                else:
                    fsm_state = FSMState(
                        user_id=str(key.user_id),
                        chat_id=str(key.chat_id),
                        thread_id=str(key.thread_id or ""),
                        data=json_data
                    )
                    session.add(fsm_state)
                session.commit()
        
        await asyncio.get_event_loop().run_in_executor(None, _set_data)

    async def get_data(self, key: StorageKey) -> Dict[str, Any]:
        """Получить данные"""
        def _get_data():
            with self.session_maker() as session:
                fsm_state = session.query(FSMState).filter_by(
                    user_id=str(key.user_id),
                    chat_id=str(key.chat_id),
                    thread_id=str(key.thread_id or "")
                ).first()
                
                if fsm_state and fsm_state.data:
                    return json.loads(fsm_state.data)
                return {}
        
        return await asyncio.get_event_loop().run_in_executor(None, _get_data)

    async def close(self) -> None:
        """Закрыть соединение"""
        pass

# BOT SETTINGS
bot = Bot(token=TOKEN)
storage = MySQLStorage(FSMSession)
dp = Dispatcher(storage=storage)

# CONNECT MIDDLEWARE
dp.update.middleware(DbSessionMiddleware(AsyncSessionLocal))

# SCHEDULER
jobstores = {'default': SQLAlchemyJobStore(url=SYNC_DB_URL)}
scheduler = AsyncIOScheduler(jobstores=jobstores, timezone='Europe/Moscow')

# KEYBOARDS
def get_services_keyboard():
    buttons = [
        [InlineKeyboardButton(text="Стрижка", callback_data="service_haircut")],
        [InlineKeyboardButton(text="Маникюр", callback_data="service_manicure")],
        [InlineKeyboardButton(text="Массаж", callback_data="service_massage")],
        [InlineKeyboardButton(text="Макияж", callback_data="service_makeup")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_dates_keyboard():
    today = date.today()
    tomorrow = today + timedelta(days=1)
    
    buttons = [
        [InlineKeyboardButton(text=f"Сегодня ({today.strftime('%d.%m')})", 
                            callback_data=f"date_{today.isoformat()}")],
        [InlineKeyboardButton(text=f"Завтра ({tomorrow.strftime('%d.%m')})", 
                            callback_data=f"date_{tomorrow.isoformat()}")],
        [InlineKeyboardButton(text="Назад", callback_data="back_to_services")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

async def get_times_keyboard(date_str: str, session: AsyncSession):
    target_date = date.fromisoformat(date_str)
    free_slots = await get_free_slots(session, target_date)
    
    if not free_slots:
        buttons = [[InlineKeyboardButton(text="Нет свободных слотов", callback_data="no_slots")]]
    else:
        buttons = []
        row = []
        for i, slot in enumerate(free_slots, 1):
            row.append(InlineKeyboardButton(text=slot, callback_data=f"time_{slot}"))
            if i % 3 == 0:
                buttons.append(row)
                row = []
        if row:
            buttons.append(row)
    
    buttons.append([InlineKeyboardButton(text="Назад", callback_data="back_to_dates")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def get_confirmation_keyboard():
    buttons = [
        [InlineKeyboardButton(text="Подтвердить", callback_data="confirm_yes")],
        [InlineKeyboardButton(text="Отменить", callback_data="confirm_no")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

# HANDLERS
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Добро пожаловать в салон красоты!\n"
        "Я помогу вам записаться на услугу.\n\n"
        "Выберите, что вас интересует:",
        reply_markup=get_services_keyboard()
    )
    await state.set_state(BookingStates.choosing_service)

@dp.callback_query(F.data.startswith("service_"))
async def service_chosen(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    service = callback.data.replace("service_", "")
    services_map = {
        "haircut": "Стрижка",
        "manicure": "Маникюр", 
        "massage": "Массаж",
        "makeup": "Макияж"
    }
    
    await state.update_data(service=services_map[service])
    await callback.message.edit_text(
        f"Вы выбрали: {services_map[service]}\n\n"
        "Теперь выберите дату:",
        reply_markup=get_dates_keyboard()
    )
    await state.set_state(BookingStates.choosing_date)
    await callback.answer()

@dp.callback_query(F.data == "back_to_services")
async def back_to_services(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "Выберите услугу:",
        reply_markup=get_services_keyboard()
    )
    await state.set_state(BookingStates.choosing_service)
    await callback.answer()

@dp.callback_query(F.data.startswith("date_"))
async def date_chosen(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    date_str = callback.data.replace("date_", "")
    await state.update_data(date=date_str)
    
    keyboard = await get_times_keyboard(date_str, session)
    await callback.message.edit_text(
        "Выберите свободное время:",
        reply_markup=keyboard
    )
    await state.set_state(BookingStates.choosing_time)
    await callback.answer()

@dp.callback_query(F.data == "back_to_dates")
async def back_to_dates(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    await callback.message.edit_text(
        "Выберите дату:",
        reply_markup=get_dates_keyboard()
    )
    await state.set_state(BookingStates.choosing_date)
    await callback.answer()

@dp.callback_query(F.data.startswith("time_"))
async def time_chosen(callback: CallbackQuery, state: FSMContext):
    time_str = callback.data.replace("time_", "")
    await state.update_data(time=time_str)
    
    data = await state.get_data()
    service = data['service']
    date_str = data['date']
    
    display_date = datetime.fromisoformat(date_str).strftime('%d.%m.%Y')
    
    await callback.message.edit_text(
        f"Проверьте данные записи:\n\n"
        f"Услуга: {service}\n"
        f"Дата: {display_date}\n"
        f"Время: {time_str}\n\n"
        f"Всё верно?",
        reply_markup=get_confirmation_keyboard()
    )
    await state.set_state(BookingStates.confirming)
    await callback.answer()

@dp.callback_query(F.data == "confirm_yes")
async def confirm_booking(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    
    service = data['service']
    booking_date = date.fromisoformat(data['date'])
    booking_time = time.fromisoformat(data['time'])
    
    appointment = await create_appointment(
        session=session,
        user_id=callback.from_user.id,
        user_name=callback.from_user.full_name,
        service=service,
        app_date=booking_date,
        app_time=booking_time
    )
    
    reminder_time = datetime.combine(booking_date, booking_time) - timedelta(hours=1)
    scheduler.add_job(
        send_reminder,
        trigger=DateTrigger(run_date=reminder_time),
        args=[callback.from_user.id, service, booking_date, booking_time],
        id=f"reminder_{appointment.id}",
        replace_existing=True
    )
    
    await callback.message.edit_text(
        f"Запись подтверждена!\n\n"
        f"Я напомню вам за час до визита.\n"
        f"Ждем вас {booking_date.strftime('%d.%m.%Y')} в {booking_time}!"
    )
    await state.clear()
    await callback.answer()

@dp.callback_query(F.data == "confirm_no")
async def cancel_booking(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "Запись отменена. Можете начать заново через /start"
    )
    await state.clear()
    await callback.answer()

# DEF REMINDERS
async def send_reminder(user_id: int, service: str, booking_date: date, booking_time: time):
    try:
        await bot.send_message(
            user_id,
            f"Напоминание!\n\n"
            f"Через час у вас запись:\n"
            f"Услуга: {service}\n"
            f"Время: {booking_time.strftime('%H:%M')}\n\n"
            f"Будем ждать вас!"
        )
        
        async with AsyncSessionLocal() as session:
            async with session.begin():
                result = await session.execute(
                    select(Appointment).where(
                        Appointment.user_id == user_id,
                        Appointment.appointment_date == booking_date,
                        Appointment.appointment_time == booking_time,
                        Appointment.reminder_sent == False
                    )
                )
                appointment = result.scalar_one_or_none()
                if appointment:
                    appointment.reminder_sent = True
                    await session.commit()
                    
    except Exception as e:
        logging.error(f"Ошибка при отправке напоминания: {e}")

#REMINDERS
async def restore_reminders():
    async with AsyncSessionLocal() as session:
        now = datetime.now()
        
        result = await session.execute(
            select(Appointment).where(
                Appointment.appointment_date >= now.date(),
                Appointment.reminder_sent == False
            )
        )
        appointments = result.scalars().all()
        
        for apt in appointments:
            apt_datetime = datetime.combine(apt.appointment_date, apt.appointment_time)
            reminder_time = apt_datetime - timedelta(hours=1)
            
            if reminder_time > now:
                scheduler.add_job(
                    send_reminder,
                    trigger=DateTrigger(run_date=reminder_time),
                    args=[apt.user_id, apt.service, apt.appointment_date, apt.appointment_time],
                    id=f"reminder_{apt.id}",
                    replace_existing=True
                )
                print(f"Восстановлено напоминание для записи {apt.id} на {reminder_time}")

#RUN BOT
async def on_startup():
    await init_db()
    await restore_reminders()
    scheduler.start()
    print("Бот запущен и готов к работе!")

async def on_shutdown():
    scheduler.shutdown()
    print("Бот остановлен")

async def main():
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())