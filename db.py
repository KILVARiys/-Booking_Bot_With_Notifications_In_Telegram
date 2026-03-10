from datetime import date, time, datetime, timedelta
from sqlalchemy import create_engine, Column, BigInteger, String, Date, Time, Boolean, DateTime, Integer, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.future import select

# Настройки MySQL
DB_USER = "root"
DB_PASS = "PASS"  # Замени на свой пароль от MySQL
DB_HOST = "localhost"
DB_PORT = "3306"
DB_NAME = "beauty_bot"

# URL для подключения
ASYNC_DB_URL = f"mysql+aiomysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
SYNC_DB_URL = f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"

# Модели данных
Base = declarative_base()

class Appointment(Base):
    __tablename__ = 'appointments'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, nullable=False, index=True)
    user_name = Column(String(255), nullable=True)  # Добавлена длина 255
    service = Column(String(100), nullable=False)   # Добавлена длина 100
    appointment_date = Column(Date, nullable=False, index=True)
    appointment_time = Column(Time, nullable=False)
    reminder_sent = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, default=datetime.now)

# Синхронный движок (для FSM storage и создания таблиц)
sync_engine = create_engine(
    SYNC_DB_URL, 
    echo=True,
    pool_size=5,
    max_overflow=10
)
SyncSession = sessionmaker(sync_engine)

# Асинхронный движок (для работы бота)
async_engine = create_async_engine(
    ASYNC_DB_URL, 
    echo=True,
    pool_size=5,
    max_overflow=10
)
AsyncSessionLocal = sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)

async def init_db():
    """Создание таблиц при первом запуске"""
    # Создаем таблицы синхронно
    Base.metadata.create_all(sync_engine)
    print("База данных MySQL инициализирована")

async def get_free_slots(session: AsyncSession, target_date: date):
    """Получение свободных слотов на дату"""
    # Все возможные слоты (с 9 до 21, шаг 1 час)
    all_slots = [f"{h:02d}:00" for h in range(9, 21)]
    
    # Занятые слоты из БД
    result = await session.execute(
        select(Appointment.appointment_time).where(
            Appointment.appointment_date == target_date
        )
    )
    busy_times = result.scalars().all()
    busy_slots = [t.strftime("%H:%M") for t in busy_times]
    
    # Свободные слоты
    free_slots = [slot for slot in all_slots if slot not in busy_slots]
    return free_slots

async def create_appointment(session: AsyncSession, user_id: int, user_name: str, 
                            service: str, app_date: date, app_time: time):
    """Создание новой записи"""
    appointment = Appointment(
        user_id=user_id,
        user_name=user_name,
        service=service,
        appointment_date=app_date,
        appointment_time=app_time
    )
    session.add(appointment)
    await session.commit()
    await session.refresh(appointment)
    return appointment

async def get_appointments_for_reminder(session: AsyncSession):
    """Получение записей для напоминания (за час до)"""
    now = datetime.now()
    reminder_time = now + timedelta(hours=1)
    
    result = await session.execute(
        select(Appointment).where(
            Appointment.appointment_date == reminder_time.date(),
            Appointment.appointment_time == reminder_time.time(),
            Appointment.reminder_sent == False
        )
    )
    return result.scalars().all()

async def mark_reminder_sent(session: AsyncSession, appointment_id: int):
    """Отметить напоминание как отправленное"""
    result = await session.execute(
        select(Appointment).where(Appointment.id == appointment_id)
    )
    appointment = result.scalar_one_or_none()
    if appointment:
        appointment.reminder_sent = True
        await session.commit()