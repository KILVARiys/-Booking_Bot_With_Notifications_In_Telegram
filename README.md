# Beauty Salon Booking Bot

Telegram бот для записи в салон красоты с системой бронирования и автоматическими напоминаниями.

## Возможности
-  Просмотр свободных слотов на сегодня и завтра
-  Выбор услуги (стрижка, маникюр, массаж, макияж)
-  Выбор времени записи
-  Подтверждение бронирования
-  Автоматические напоминания за час до записи
-  Сохранение состояния диалога при перезапуске
-  Восстановление напоминаний после рестарта

## Технологии
- Python 3.13+
- aiogram 3.x
- MySQL 8.0+
- SQLAlchemy 2.0
- APScheduler
- aiomysql / pymysql

## Установка

1. **Клонировать репозиторий**
   ```bash
   git clone https://github.com/yourusername/beauty-salon-bot.git
   cd beauty-salon-bot
   ```

2. **Создать виртуальное окружение**
   ```bash
   python -m venv venv
   source venv/bin/activate  # для Linux/Mac
   venv\Scripts\activate     # для Windows
   ```

3. **Установить зависимости**
   ```bash
   pip install -r requirements.txt
   ```

## Настройка MySQL

1. **Установить MySQL**
   - Скачать MySQL Installer с официального сайта
   - Установить MySQL Server и MySQL Workbench

2. **Создать базу данных**
   ```sql
   CREATE DATABASE beauty_bot CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```

3. **Настроить пользователя** (если нужно)
   ```sql
   ALTER USER 'root'@'localhost' IDENTIFIED WITH mysql_native_password BY 'your_password';
   FLUSH PRIVILEGES;
   ```

## Конфигурация

**Файл `db.py`**
```python
DB_USER = "root"          # пользователь MySQL
DB_PASS = "your_password" # пароль MySQL
DB_HOST = "localhost"     # хост MySQL
DB_PORT = "3306"          # порт MySQL
DB_NAME = "beauty_bot"    # название базы данных
```

**Файл `main.py`**
```python
TOKEN = "YOUR_BOT_TOKEN"  # токен от @BotFather
```

## Запуск

1. **Запустить MySQL сервер**
   - Windows: Services → MySQL → Start
   - Linux: `sudo systemctl start mysql`

2. **Запустить бота**
   ```bash
   python main.py
   ```

3. **Остановка**
   - Нажать `Ctrl + C` в терминале

## Структура проекта
```
beauty-salon-bot/
│
├── main.py          # Основной файл бота
├── db.py            # Работа с базой данных
├── requirements.txt # Зависимости
└── README.md        # Документация
```

## Использование

1. Запустить бота командой `/start`
2. Выбрать услугу из меню
3. Выбрать дату (сегодня или завтра)
4. Выбрать свободное время
5. Подтвердить запись

Бот автоматически отправит напоминание за час до записи.

## Возможные проблемы

**Ошибка подключения к MySQL**
- Проверить, запущен ли сервер MySQL
- Проверить правильность пароля в `db.py`
- Выполнить `ALTER USER` для смены типа аутентификации

**Ошибка "VARCHAR requires a length"**
- Убедиться, что во всех моделях указана длина для String полей

**Ошибка "Unknown database 'beauty_bot'"**
- Создать базу данных через MySQL Workbench или командную строку

## Требования
- Python 3.13 или выше
- MySQL 8.0 или выше
- Windows / Linux / macOS
