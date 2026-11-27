import os
import logging
import sqlite3
import uuid
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from yookassa import Configuration, Payment

# === НАСТРОЙКИ ЮKASSA ===
SHOP_ID = os.getenv("YOOKASSA_SHOP_ID") # ID магазина (например, 390540012)
SECRET_KEY = os.getenv("YOOKASSA_SECRET_KEY") # Твой ключ live_...
Configuration.account_id = SHOP_ID
Configuration.secret_key = SECRET_KEY

TOKEN = os.getenv("BOT_TOKEN")

PDF_URL = "https://drive.google.com/file/d/15eUb63cqzh_n68ezHcUNug4y2NPAeT7M/preview"
WORKBOOK_URL = "https://drive.google.com/file/d/1hyeYWQdy1hRlJLgum9yhoP4JPdgr0TmO/preview"
CHANNEL_URL = "https://t.me/+CbHn5jGfCaU0MjUy"

PRIVACY_URL = "https://docs.google.com/document/d/1PKhNnMkITNOav1cF5zXd7bAzLOPMBCDdrxuy8oJvRrM/preview"
PERSONAL_DATA_URL = "https://docs.google.com/document/d/1qhu6-vFlOWANxC5rkegoC2AefIxC_sHfsNuLWdtWRo4/preview"
RECLAMA_URL = "https://docs.google.com/document/d/1pFqfB3NcELt_7Upqe9bL3uiuWeKWg29VU83rC6VpIRE/preview"

DB_PATH = "payments.db"
logging.basicConfig(level=logging.INFO)

# Временное хранилище для email (чтобы не усложнять БД)
user_emails = {}

menu = InlineKeyboardMarkup([
    [InlineKeyboardButton("🛒 Что входит", callback_data="product")],
    [InlineKeyboardButton("💳 Оплатить 990 ₽", callback_data="pay")]
])
back = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="back")]])

# ---------- Работа с БД ----------
def init_db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            payment_id TEXT PRIMARY KEY,
            user_id INTEGER,
            email TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def mark_payment_processed(payment_id: str, user_id: int, email: str = "") -> bool:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO payments (payment_id, user_id, email) VALUES (?, ?, ?)",
            (payment_id, user_id, email)
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def is_payment_done(payment_id: str) -> bool:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM payments WHERE payment_id = ?", (payment_id,))
    result = cur.fetchone()
    conn.close()
    return bool(result)

# ---------- Хендлеры ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🦊 Привет. Это Лисса.\n\n"
        "Ты попал в игру, которая меняет мышление.\n\n"
        "30 дней. 10–15 целей. Один фокус.\n\n"
        "Нажми «Что входит» — расскажу подробнее.",
        reply_markup=menu
    )

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    data = query.data

    if data == "product":
        await query.edit_message_text(
            "🛒 Лисса.Ai: Эволюция\n\n"
            "Что входит:\n"
            "— Гайд «От глобального к локальному» (PDF)\n"
            "— Рабочая тетрадь на 30 дней (PDF)\n"
            "— Закрытый канал с ежедневной мотивацией\n\n"
            "Цена: 990 ₽ (разово)\n\n"
            "Нажми «Оплатить», чтобы получить доступ.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("💳 Оплатить 990 ₽", callback_data="pay")],
                [InlineKeyboardButton("⬅️ Назад", callback_data="back")]
            ])
        )
        return

    if data == "back":
        await query.edit_message_text("Готов начать?", reply_markup=menu)
        return

    if data == "pay":
        await query.edit_message_text(
            "📋 Перед оплатой подтверди, пожалуйста:\n\n"
            "1️⃣ Я ознакомлен(а) и согласен(на) с Политикой в отношении обработки персональных данных\n\n"
            "2️⃣ Я даю согласие на обработку персональных данных\n\n"
            "3️⃣ Я согласен(на) на получение информационных и рекламных сообщений\n\n"
            "Нажимая «Подтверждаю», ты соглашаешься со всеми тремя пунктами.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📄 Политика", url=PRIVACY_URL)],
                [InlineKeyboardButton("📄 Согласие на обработку", url=PERSONAL_DATA_URL)],
                [InlineKeyboardButton("📄 Рекламная рассылка", url=RECLAMA_URL)],
                [InlineKeyboardButton("✅ Подтверждаю", callback_data="confirm")],
                [InlineKeyboardButton("❌ Отмена", callback_data="back")]
            ])
        )
        return

    if data == "confirm":
        context.user_data["agreed"] = True
        await query.edit_message_text(
            "📧 Теперь укажи свой email для получения чека.\n\n"
            "Напиши его в чат:"
        )
        context.user_data["awaiting_email"] = True
        return

async def handle_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    email = update.message.text.strip()

    if "@" not in email or "." not in email:
        await update.message.reply_text("❌ Это не похоже на email. Попробуй снова.")
        return

    user_emails[user_id] = email
    context.user_data["awaiting_email"] = False

    await update.message.reply_text(f"✅ Email сохранён: {email}\n\nСоздаю ссылку на оплату...")

    try:
        # Создаем платеж через API ЮKassa
        idempotence_key = str(uuid.uuid4())
        payment = Payment.create({
            "amount": {
                "value": "990.00",
                "currency": "RUB"
            },
            "confirmation": {
                "type": "redirect",
                "return_url": "https://t.me/LissaAibot_bot" # Ссылка, куда вернется человек после оплаты
            },
            "capture": True,
            "description": "Лисса.Ai: Эволюция (Гайд + Тетрадь + Канал)",
            "receipt": {
                "customer": {"email": email},
                "items": [{
                    "description": "Цифровой продукт Лисса.Ai",
                    "quantity": "1.00",
                    "amount": {"value": "990.00", "currency": "RUB"},
                    "vat_code": 1,
                    "payment_subject": "service",
                    "payment_mode": "full_payment"
                }]
            }
        }, idempotence_key)

        payment_id = payment.id
        confirmation_url = payment.confirmation.confirmation_url

        # Сохраняем ID платежа в базу (как "ожидающий")
        mark_payment_processed(payment_id, user_id, email)

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("💳 Перейти к оплате", url=confirmation_url)],
            [InlineKeyboardButton("✅ Я оплатил", callback_data=f"check_{payment_id}")]
        ])

        await update.message.reply_text(
            "Ссылка на оплату готова! 👇\n\n"
            "После того как оплатишь, нажми кнопку «Я оплатил», чтобы получить материалы.",
            reply_markup=keyboard
        )

    except Exception as e:
        await update.message.reply_text("Ошибка при создании платежа. Попробуй позже.")
        logging.error(f"Ошибка ЮKassa: {e}")

async def check_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    data = query.data
    payment_id = data.split("_")[1]
    
    try:
        payment = Payment.find_one(payment_id)
        if payment.status == "succeeded":
            # Проверяем, не выдали ли уже доступ
            if not is_payment_done(f"done_{payment_id}"):
                mark_payment_processed(f"done_{payment_id}", query.from_user.id, "")
                await query.edit_message_text(
                    "✅ Оплата получена!\n\n"
                    f"📘 Твой гайд: {PDF_URL}\n\n"
                    f"📝 Твоя рабочая тетрадь: {WORKBOOK_URL}\n\n"
                    f"📢 Ссылка на канал: {CHANNEL_URL}\n\n"
                    "Заходи в канал и закрепи его.\n"
                    "Твой ритм начинается сегодня."
                )
            else:
                await query.edit_message_text("Ты уже получил доступ. Проверь сообщения выше.")
        else:
            await query.edit_message_text("⏳ Оплата еще не поступила. Если ты только что оплатил, подожди 1-2 минуты и нажми кнопку снова.")
    except Exception as e:
        await query.edit_message_text("Ошибка при проверке платежа.")
        logging.error(f"Ошибка проверки: {e}")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("awaiting_email"):
        await handle_email(update, context)
        return
    await update.message.reply_text("Напиши /start, чтобы начать.")

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(check_payment, pattern="^check_"))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print("✅ Бот запущен...")
    app.run_polling()

if __name__ == "__main__":
    main()
