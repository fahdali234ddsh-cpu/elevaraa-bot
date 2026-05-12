import sqlite3
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import imaplib
import email
import re
import requests
import os
import poplib
import time
import logging
from flask import Flask
import threading


# ==========================================
# إعداد نظام تسجيل الأخطاء (Logging)
# ==========================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("bot_errors.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# ==========================================
# الإعدادات - يجب تعديلها بقيمك الحقيقية
# ==========================================
TELEGRAM_BOT_TOKEN = "8678400280:AAETxWFtMJlZ_sNJapkCQcyDmtk4YubupLY"

# مفتاح API الخاص بمتجر tjar.sa - افتح لوحة التحكم > المطورون > أنشئ مفتاح API
TJAR_API_KEY = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJpc3MiOiJlNzVhYTUzMmFmODI1ZDE3OWMyNTNjM2FiZmU2NmJjYmI0MjI4NDZjNDU1ZDUyYjAyMGY1NjM5Mjc4MTZjMzJhIiwic3ViIjoiN2NhcnYiLCJ0eXBlIjoidGVuYW50IiwianRpIjoiY2UxZDg4YzQ5NmVhMGZmMDQ5NjhjOGUyNWI2MjFkMDIiLCJpYXQiOjE3Nzg0MzAyNDgsImV4cCI6MTg3MzAzODI0OH0.oc7LGAbCTW57P-ko1qx6-QBY63Ot6OOK3GyfCW0R0bE"

# رابط API متجرك على tjar
TJAR_API_URL = "https://elevaraa.net/api/core/v1"

# معرف المدير على تيليجرام (لاستقبال الإشعارات)
ADMIN_TELEGRAM_ID = 7520110958

# يوزر الدعم الفني
SUPPORT_USERNAME = "@ElevaraaSupport"

# الإيميل الافتراضي - البوت يكتشف النوع تلقائياً
# يدعم: Gmail, Outlook, Hotmail, Live
DEFAULT_IMAP_SERVER = "outlook.office365.com"

# ==========================================
# تهيئة البوت
# ==========================================
bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)

# ==========================================
# قاعدة البيانات المحلية
# ==========================================
def setup_database():
    conn = sqlite3.connect('elevaraa_store.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        app_password TEXT NOT NULL,
        status TEXT DEFAULT 'available'
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS customers (
        telegram_id INTEGER PRIMARY KEY,
        username TEXT
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS orders (
        order_number TEXT PRIMARY KEY,
        telegram_id INTEGER,
        email TEXT,
        delivery_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.commit()
    conn.close()

def query_db(query, args=(), fetchone=False, commit=False):
    conn = sqlite3.connect('elevaraa_store.db')
    cursor = conn.cursor()
    cursor.execute(query, args)
    if commit:
        conn.commit()
        result = True
    else:
        result = cursor.fetchone() if fetchone else cursor.fetchall()
    conn.close()
    return result

# ==========================================
# التحقق من الطلب عبر Tjar API
# ==========================================
def resolve_order_id(order_number_str):
    """
    يحوّل رقم الطلب الذي يراه العميل إلى الـ ID الداخلي للـ API.
    
    elevaraa.net يعرض للعميل order_id مثل '262003'
    لكن الـ API يقبل فقط الـ ID الداخلي '2003'.
    
    نجرب أولاً الرقم كما هو، وإن فشل نجرب إزالة الـ prefix '26'.
    """
    candidates = [order_number_str]
    # إزالة prefix الموقع (مثل '26') إذا كان الرقم طويلاً
    if len(order_number_str) > 4 and order_number_str.startswith("26"):
        candidates.append(order_number_str[2:])
    return candidates


def verify_order_from_tjar(order_number):
    """
    يتحقق من الطلب مباشرة من متجر tjar.sa
    يعيد بيانات الطلب أو None إذا لم يوجد
    """
    if TJAR_API_KEY == "YOUR_TJAR_API_KEY_HERE":
        return {"error": "api_not_configured"}

    headers = {
        "Authorization": f"Bearer {TJAR_API_KEY}",
        "Accept": "application/json",
        "Accept-Language": "ar",
        "Content-Type": "application/json"
    }
    try:
        # نجرب كل الـ IDs المحتملة (الرقم الأصلي + بدون prefix)
        for candidate_id in resolve_order_id(order_number):
            url = f"{TJAR_API_URL}/orders/{candidate_id}"
            response = requests.get(url, headers=headers, timeout=10)

            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "success":
                    print(f"Order found with ID: {candidate_id}")
                    return data.get("data")
            elif response.status_code == 404:
                continue  # جرب الـ ID التالي
            else:
                print(f"Tjar API Error: {response.status_code} - {response.text}")
                return None
        
        return None  # لم يُعثر على الطلب بأي تنسيق
    except requests.exceptions.RequestException as e:
        print(f"Connection error: {e}")
        return None

def is_order_paid(order_data):
    """
    يتحقق هل الطلب مدفوع فعلاً.
    متجر elevaraa.net يستخدم payment_status.value = 'success' للدفع المكتمل.
    """
    if not order_data:
        return False
    payment_status = order_data.get("payment_status", {})
    if isinstance(payment_status, dict):
        status_value = payment_status.get("value", "")
    else:
        status_value = str(payment_status)
    # القيم المقبولة: success (elevaraa.net), paid, completed
    return status_value.lower() in ["paid", "completed", "success", "مدفوع"]

# ==========================================
# اكتشاف خادم IMAP تلقائياً حسب نوع الإيميل
# ==========================================
def get_imap_server(email_address):
    """يكتشف خادم IMAP تلقائياً بناءً على نطاق الإيميل"""
    email_lower = email_address.lower()
    if "@gmail.com" in email_lower:
        return "imap.gmail.com"
    elif any(d in email_lower for d in ["@outlook.com", "@hotmail.com", "@live.com", "@msn.com", "@windowslive.com"]):
        return "outlook.office365.com"
    else:
        return DEFAULT_IMAP_SERVER


# ==========================================
# جلب كود OTP (يدعم IMAP لـ Outlook/Gmail و POP3 لـ InstAddr)
# ==========================================
def fetch_openai_otp(email_address, app_password):
    try:
        email_lower = email_address.lower()

        # InstAddr / kuku.lu → POP3
        if any(d in email_lower for d in ["@nemomo.org", "@newaddr.com", "kuku.lu",
                                           "@ak.gy", "@mepo.uk", "@exwa.org",
                                           "@postm.net", "@pwpwa.com", "@akugu.com"]):
            print(f"[POP3] Connecting for: {email_address}")
            try:
                pop3 = poplib.POP3_SSL('pop3.kuku.lu', 995, timeout=15)
                # في InstAddr، أحياناً يكون اسم المستخدم هو الإيميل بالكامل، وأحياناً الجزء الأول فقط
                # سنحاول الدخول بالإيميل الكامل أولاً
                pop3.user(email_address)
                pop3.pass_(app_password)
            except Exception as e:
                # إذا فشل، نحاول الجزء قبل الـ @ فقط (في حال كان هو المعتمد)
                if "Invalid login" in str(e) or "AUTH" in str(e):
                    try:
                        user_part = email_address.split("@")[0]
                        pop3 = poplib.POP3_SSL('pop3.kuku.lu', 995, timeout=15)
                        pop3.user(user_part)
                        pop3.pass_(app_password)
                    except:
                        return (f"❌ *خطأ في الدخول لبريد InstAddr*\n\n"
                                f"الرسالة: `{str(e)}`\n\n"
                                f"💡 *الحل:* تأكد من استخدام (كلمة مرور ربط البريد) وليس كلمة مرور التطبيق العادية.\n"
                                f"تجدها في التطبيق تحت: الإعدادات -> ربط برنامج البريد (PC).")
                else:
                    raise e

            num_messages = len(pop3.list()[1])
            if num_messages == 0:
                pop3.quit()
                return ("⏳ لم يصل كود الدخول بعد.\n\n"
                        "💡 *ماذا تفعل الآن؟*\n"
                        "1️⃣ تأكد أنك ضغطت على (إرسال الكود) داخل موقع ChatGPT.\n"
                        "2️⃣ انتظر 30 ثانية ثم اضغط على زر (جلب كود جديد) بالأسفل.\n"
                        "3️⃣ إذا استمرت المشكلة، قد يكون الحساب يحتاج لتسجيل دخول يدوي لأول مرة.")
            resp, msg_lines, _ = pop3.retr(num_messages)
            pop3.quit()
            msg = email.message_from_bytes(b'\n'.join(msg_lines))
            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        body = part.get_payload(decode=True).decode('utf-8', errors='ignore')
                        break
            else:
                body = msg.get_payload(decode=True).decode('utf-8', errors='ignore')
            match = re.search(r'\b(\d{6})\b', body)
            if match:
                return (f"✅ *تم استلام الكود بنجاح!*\n\n"
                        f"🔑 كود الدخول:\n`{match.group(1)}`\n\n"
                        f"⚠️ الكود صالح لمدة 10 دقائق فقط.")
            return "⚠️ وصلت رسالة لكن لم يُعثر على كود. حاول طلب الكود مجدداً."

        # Gmail / Outlook / Hotmail / Live → IMAP
        else:
            imap_server = get_imap_server(email_address)
            print(f"[IMAP] Server: {imap_server} | Email: {email_address}")
            mail = imaplib.IMAP4_SSL(imap_server, 993)
            mail.login(email_address, app_password)
            mail.select("INBOX")

            # البحث عن رسائل OpenAI (يدعم النطاقات المختلفة مثل tm.openai.com)
            search_query = '(OR (FROM "noreply@openai.com") (FROM "noreply@tm.openai.com"))'
            
            _, messages = mail.search(None, f'(UNSEEN {search_query})')
            email_ids = messages[0].split()

            # إذا ما فيه غير مقروء، ابحث في كل الرسائل
            if not email_ids:
                _, messages = mail.search(None, search_query)
                email_ids = messages[0].split()

            if not email_ids:
                mail.logout()
                return ("⏳ لم يصل كود الدخول بعد.\n\n"
                        "💡 *ماذا تفعل الآن؟*\n"
                        "1️⃣ تأكد أنك ضغطت على (إرسال الكود) داخل موقع ChatGPT.\n"
                        "2️⃣ انتظر 30 ثانية ثم اضغط على زر (جلب كود جديد) بالأسفل.\n"
                        "3️⃣ إذا استمرت المشكلة، قد يكون الحساب يحتاج لتسجيل دخول يدوي لأول مرة.")

            _, msg_data = mail.fetch(email_ids[-1], '(RFC822)')
            mail.logout()
            return parse_email_for_otp(msg_data)

    except imaplib.IMAP4.error as e:
        return (f"❌ *خطأ في تسجيل الدخول للإيميل*\n\n"
                f"`{str(e)}`\n\n"
                f"تأكد أن كلمة مرور التطبيق صحيحة وأن IMAP مفعّل في إعدادات Outlook.")
    except Exception as e:
        return f"❌ *حدث خطأ أثناء جلب الكود*\n\n`{str(e)}`"

def parse_email_for_otp(msg_data):
    try:
        for response_part in msg_data:
            if isinstance(response_part, tuple):
                msg = email.message_from_bytes(response_part[1])
                body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain":
                            body += part.get_payload(decode=True).decode('utf-8', errors='ignore')
                        elif part.get_content_type() == "text/html" and not body:
                            body += part.get_payload(decode=True).decode('utf-8', errors='ignore')
                else:
                    body = msg.get_payload(decode=True).decode('utf-8', errors='ignore')

                match = re.search(r'\b(\d{6})\b', body)
                if match:
                    return f"✅ *تم استلام الكود بنجاح!*\n\n🔑 كود الدخول:\n`{match.group(1)}`\n\n⚠️ الكود صالح لمدة 10 دقائق فقط."
        return "⚠️ وصلت رسالة من OpenAI لكن لم يُعثر على كود بداخلها. حاول طلب الكود مجدداً."
    except Exception as e:
        return f"❌ *خطأ في تحليل الرسالة*\n\n`{str(e)}`"

# ==========================================
# لوحات الأزرار
# ==========================================
def main_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📦 استلام اشتراكي", callback_data="get_account"),
        InlineKeyboardButton("🔑 كود الدخول OTP", callback_data="get_otp")
    )
    markup.add(
        InlineKeyboardButton("📋 اشتراكي الحالي", callback_data="my_account")
    )
    markup.add(
        InlineKeyboardButton("🎧 تواصل مع الدعم", callback_data="support")
    )
    return markup

def after_delivery_menu():
    """أزرار تظهر بعد تسليم الحساب مباشرة"""
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(
        InlineKeyboardButton("🔑 استلام كود الدخول OTP الآن", callback_data="get_otp"),
        InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="back_home")
    )
    return markup

def otp_retry_menu():
    """أزرار بعد إرسال OTP"""
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("🔄 جلب كود جديد", callback_data="get_otp"),
        InlineKeyboardButton("🏠 الرئيسية", callback_data="back_home")
    )
    markup.add(
        InlineKeyboardButton("🎧 تواصل مع الدعم", callback_data="support")
    )
    return markup

def back_home_menu():
    markup = InlineKeyboardMarkup(row_width=1)
    markup.add(InlineKeyboardButton("🏠 العودة للقائمة الرئيسية", callback_data="back_home"))
    return markup

def admin_menu(available, sold, total_orders, customers):
    text = (
        f"🔧 *لوحة تحكم المدير — Elevaraa*\n"
        f"{'━'*22}\n\n"
        f"📦 متاح: `{available}` حساب\n"
        f"🔴 مباع: `{sold}` حساب\n"
        f"🛒 الطلبات: `{total_orders}`\n"
        f"👥 العملاء: `{customers}`"
    )
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("📋 آخر الطلبات", callback_data="admin_orders"),
        InlineKeyboardButton("📦 المخزون", callback_data="admin_inventory")
    )
    markup.add(
        InlineKeyboardButton("➕ إضافة حساب", callback_data="admin_add_account")
    )
    return text, markup

# ==========================================
# أوامر البوت
# ==========================================
@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.clear_step_handler_by_chat_id(message.chat.id)
    telegram_id = message.chat.id
    username = message.chat.username
    first_name = message.chat.first_name or ""
    query_db(
        "INSERT OR IGNORE INTO customers (telegram_id, username) VALUES (?, ?)",
        (telegram_id, username), commit=True
    )
    welcome_text = (
        f"✨ *أهلاً {first_name}!*\n"
        f"{'━'*22}\n\n"
        f"🤖 مرحباً بك في *بوت Elevaraa*\n"
        f"نوفر لك اشتراكات *ChatGPT Plus* بشكل فوري وآلي 🚀\n\n"
        f"📌 *اختر ما تريد من القائمة:*"
    )
    bot.reply_to(message, welcome_text, reply_markup=main_menu(), parse_mode="Markdown")


@bot.message_handler(commands=['admin'])
def admin_panel(message):
    """لوحة تحكم المدير"""
    if message.chat.id != ADMIN_TELEGRAM_ID:
        return
    av = query_db("SELECT COUNT(*) FROM accounts WHERE status='available'", fetchone=True)[0]
    sl = query_db("SELECT COUNT(*) FROM accounts WHERE status='sold'", fetchone=True)[0]
    to = query_db("SELECT COUNT(*) FROM orders", fetchone=True)[0]
    cu = query_db("SELECT COUNT(*) FROM customers", fetchone=True)[0]
    text, markup = admin_menu(av, sl, to, cu)
    bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="Markdown")


# ==========================================
# معالج الضغط على الأزرار
# ==========================================
@bot.callback_query_handler(func=lambda call: True)
def handle_query(call):
    telegram_id = call.message.chat.id
    bot.clear_step_handler_by_chat_id(telegram_id)
    bot.answer_callback_query(call.id)

    # ── رئيسية ──
    if call.data == "back_home":
        welcome_text = (
            f"🏠 *القائمة الرئيسية — Elevaraa*\n"
            f"{'━'*22}\n\n"
            f"📌 اختر الخدمة المطلوبة:"
        )
        bot.send_message(telegram_id, welcome_text, reply_markup=main_menu(), parse_mode="Markdown")

    # ── استلام الاشتراك ──
    elif call.data == "get_account":
        msg = bot.send_message(
            telegram_id,
            "📦 *استلام اشتراك ChatGPT Plus*\n"
            f"{'━'*22}\n\n"
            "📝 أرسل *رقم طلبك* الآن:\n"
            "_(يمكنك إيجاده في رسالة تأكيد الطلب من الموقع)_",
            parse_mode="Markdown",
            reply_markup=back_home_menu()
        )
        bot.register_next_step_handler(msg, process_order_number)

    # ── كود OTP ──
    elif call.data == "get_otp":
        bot.send_message(telegram_id, "🔍 *جاري البحث عن اشتراكك...*", parse_mode="Markdown")
        user_order = query_db(
            "SELECT email FROM orders WHERE telegram_id = ? ORDER BY delivery_date DESC LIMIT 1",
            (telegram_id,), fetchone=True
        )
        if not user_order:
            markup = InlineKeyboardMarkup(row_width=1)
            markup.add(
                InlineKeyboardButton("📦 استلام اشتراك أولاً", callback_data="get_account"),
                InlineKeyboardButton("🏠 الرئيسية", callback_data="back_home")
            )
            bot.send_message(
                telegram_id,
                "❌ *لا يوجد اشتراك مرتبط بحسابك*\n\n"
                "قم باستلام اشتراكك أولاً عبر إدخال رقم الطلب.",
                reply_markup=markup, parse_mode="Markdown"
            )
            return
        target_email = user_order[0]
        account_data = query_db(
            "SELECT app_password FROM accounts WHERE email = ?",
            (target_email,), fetchone=True
        )
        if not account_data:
            bot.send_message(
                telegram_id,
                "❌ خطأ في بيانات الحساب.\nتواصل مع الدعم الفني.",
                reply_markup=back_home_menu()
            )
            return
        bot.send_message(
            telegram_id,
            f"📬 *جاري جلب الكود من البريد...*\n`{target_email}`",
            parse_mode="Markdown"
        )
        otp_result = fetch_openai_otp(target_email, account_data[0])
        bot.send_message(telegram_id, otp_result, parse_mode="Markdown", reply_markup=otp_retry_menu())

    # ── اشتراكي الحالي ──
    elif call.data == "my_account":
        user_order = query_db(
            "SELECT email, delivery_date FROM orders WHERE telegram_id = ? ORDER BY delivery_date DESC LIMIT 1",
            (telegram_id,), fetchone=True
        )
        if not user_order:
            bot.send_message(
                telegram_id,
                "📋 *اشتراكي الحالي*\n\n❌ لا يوجد اشتراك مرتبط بحسابك.",
                reply_markup=back_home_menu(), parse_mode="Markdown"
            )
            return
        email, date = user_order
        acc = query_db("SELECT app_password FROM accounts WHERE email = ?", (email,), fetchone=True)
        password = acc[0] if acc else "راجع الدعم"
        text = (
            f"📋 *اشتراكي الحالي*\n"
            f"{'━'*22}\n\n"
            f"📧 *الإيميل:*\n`{email}`\n\n"
            f"🔐 *كلمة المرور:*\n`{password}`\n\n"
            f"📅 تاريخ الاستلام: `{date[:10]}`"
        )
        markup = InlineKeyboardMarkup(row_width=1)
        markup.add(
            InlineKeyboardButton("🔑 استلام كود OTP", callback_data="get_otp"),
            InlineKeyboardButton("🏠 الرئيسية", callback_data="back_home")
        )
        bot.send_message(telegram_id, text, reply_markup=markup, parse_mode="Markdown")

    # ── الدعم الفني ──
    elif call.data == "support":
        text = (
            f"🎧 *الدعم الفني — Elevaraa*\n"
            f"{'━'*22}\n\n"
            f"💬 للتواصل المباشر مع فريق الدعم:\n"
            f"👉 {SUPPORT_USERNAME}\n\n"
            f"⏰ متاحون: *24/7* لخدمتك"
        )
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🏠 العودة للرئيسية", callback_data="back_home"))
        bot.send_message(telegram_id, text, reply_markup=markup, parse_mode="Markdown")

    # ── لوحة المدير ──
    elif call.data == "admin_orders" and telegram_id == ADMIN_TELEGRAM_ID:
        orders = query_db("SELECT order_number, email, delivery_date FROM orders ORDER BY delivery_date DESC LIMIT 10")
        if not orders:
            bot.send_message(telegram_id, "🛒 لا توجد طلبات بعد.", reply_markup=back_home_menu())
            return
        text = f"📋 *آخر 10 طلبات*\n{'━'*22}\n\n"
        for o in orders:
            text += f"🔹 `{o[0]}` — `{o[1]}` — {o[2][:10]}\n"
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🔙 لوحة التحكم", callback_data="admin_refresh"))
        bot.send_message(telegram_id, text, reply_markup=markup, parse_mode="Markdown")

    elif call.data == "admin_inventory" and telegram_id == ADMIN_TELEGRAM_ID:
        accounts = query_db("SELECT email, status FROM accounts ORDER BY status")
        if not accounts:
            bot.send_message(telegram_id, "📦 المخزون فارغ.", reply_markup=back_home_menu())
            return
        av = sum(1 for a in accounts if a[1] == 'available')
        sl = sum(1 for a in accounts if a[1] == 'sold')
        text = f"📦 *المخزون الحالي*\n{'━'*22}\n\n✅ متاح: {av} | 🔴 مباع: {sl}\n\n"
        for a in accounts:
            icon = "✅" if a[1] == "available" else "🔴"
            text += f"{icon} `{a[0]}`\n"
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("🔙 لوحة التحكم", callback_data="admin_refresh"))
        bot.send_message(telegram_id, text, reply_markup=markup, parse_mode="Markdown")

    elif call.data == "admin_add_account" and telegram_id == ADMIN_TELEGRAM_ID:
        msg = bot.send_message(
            telegram_id,
            "➕ *إضافة حساب جديد*\n"
            f"{'━'*22}\n\n"
            "أرسل البيانات بالتنسيق:\n"
            "`email@outlook.com:كلمة_المرور`",
            parse_mode="Markdown"
        )
        bot.register_next_step_handler(msg, admin_process_add_account)

    elif call.data == "admin_refresh" and telegram_id == ADMIN_TELEGRAM_ID:
        av = query_db("SELECT COUNT(*) FROM accounts WHERE status='available'", fetchone=True)[0]
        sl = query_db("SELECT COUNT(*) FROM accounts WHERE status='sold'", fetchone=True)[0]
        to = query_db("SELECT COUNT(*) FROM orders", fetchone=True)[0]
        cu = query_db("SELECT COUNT(*) FROM customers", fetchone=True)[0]
        text, markup = admin_menu(av, sl, to, cu)
        bot.send_message(telegram_id, text, reply_markup=markup, parse_mode="Markdown")


# ==========================================
# معالجة رقم الطلب
# ==========================================
def process_order_number(message):
    order_number = message.text.strip()
    telegram_id = message.chat.id

    # تنظيف الإدخال من علامة المربع إن وجدت
    order_number = order_number.replace("#", "").strip()

    # تحقق من صحة الإدخال (نقبل أرقاماً فقط)
    if not order_number.isdigit():
        bot.send_message(telegram_id, "⚠️ رقم الطلب يجب أن يكون أرقاماً فقط.\nمثال: `262003` أو `2003`", parse_mode="Markdown")
        return

    bot.send_message(telegram_id, "⏳ جاري التحقق من طلبك في المتجر...")

    # 1) هل سُلِّم هذا الطلب من قبل؟
    existing = query_db(
        "SELECT email FROM orders WHERE order_number = ?",
        (order_number,), fetchone=True
    )
    if existing:
        assigned_email = existing[0]
        # هل هو نفس العميل؟
        owner = query_db(
            "SELECT telegram_id FROM orders WHERE order_number = ?",
            (order_number,), fetchone=True
        )
        if owner and owner[0] == telegram_id:
            account_data = query_db(
                "SELECT app_password FROM accounts WHERE email = ?",
                (assigned_email,), fetchone=True
            )
            password = account_data[0] if account_data else "راجع الدعم الفني"
            bot.send_message(
                telegram_id,
                f"ℹ️ *هذا الطلب سبق تسليمه لك:*\n\n"
                f"📧 الإيميل: `{assigned_email}`\n"
                f"🔐 كلمة المرور: `{password}`\n\n"
                f"اضغط على (استلام كود OTP) للدخول.",
                parse_mode="Markdown",
                reply_markup=main_menu()
            )
        else:
            bot.send_message(
                telegram_id,
                "⚠️ هذا الطلب تم تسليمه لعميل آخر.\n\nإذا كان هذا خطأ، تواصل مع الدعم الفني.",
                reply_markup=main_menu()
            )
        return

    # 2) التحقق من الطلب عبر Tjar API
    order_data = verify_order_from_tjar(order_number)

    if order_data is None:
        bot.send_message(
            telegram_id,
            "❌ *رقم الطلب غير موجود في المتجر.*\n\n"
            "تأكد من الرقم الصحيح من رسالة تأكيد الطلب.",
            parse_mode="Markdown",
            reply_markup=main_menu()
        )
        return

    if isinstance(order_data, dict) and order_data.get("error") == "api_not_configured":
        bot.send_message(
            telegram_id,
            "⚠️ البوت قيد الإعداد. تواصل مع الدعم الفني.",
            reply_markup=main_menu()
        )
        # إشعار المدير
        bot.send_message(ADMIN_TELEGRAM_ID, "⚠️ تنبيه: TJAR_API_KEY غير مضبوط!")
        return

    # 3) التحقق من حالة الدفع
    if not is_order_paid(order_data):
        payment_status = order_data.get("payment_status", {})
        if isinstance(payment_status, dict):
            status_label = payment_status.get("label", {}).get("ar", "غير مدفوع")
        else:
            status_label = str(payment_status)

        bot.send_message(
            telegram_id,
            f"⚠️ *حالة الدفع: {status_label}*\n\n"
            f"لم يتم تأكيد الدفع بعد.\n"
            f"إذا كنت دفعت للتو، انتظر دقيقتين وحاول مجدداً.",
            parse_mode="Markdown",
            reply_markup=main_menu()
        )
        return

    # 3.5) التحقق أن الطلب يحتوي على منتج ChatGPT
    # نجعله مرناً حالياً لتجنب الأخطاء في حال كان اسم المنتج مختلفاً في المتجر
    order_details = order_data.get("order_details", [])
    products = order_data.get("products", [])
    
    # تحويل أسماء المنتجات لنص واحد للبحث فيه
    all_names = str(order_details).lower() + str(products).lower()
    
    # يمكنك تفعيل هذا الخيار لاحقاً إذا أردت منع تسليم المنتجات الأخرى
    # if "chatgpt" not in all_names and "chat gpt" not in all_names and "شات" not in all_names:
    #     bot.send_message(telegram_id, "⚠️ تحذير: لم نتعرف على اسم (ChatGPT) في هذا الطلب، ولكن سيتم تسليم الحساب للتجربة.")

    # 4) سحب حساب من المخزون
    available = query_db(
        "SELECT email, app_password FROM accounts WHERE status = 'available' LIMIT 1",
        fetchone=True
    )

    if not available:
        bot.send_message(
            telegram_id,
            "❌ *نفد المخزون مؤقتاً!*\n\n"
            f"تواصل مع الدعم الفني: {SUPPORT_USERNAME}",
            parse_mode="Markdown"
        )
        # إشعار المدير
        customer_name = order_data.get("name", "غير معروف")
        bot.send_message(
            ADMIN_TELEGRAM_ID,
            f"🚨 *تنبيه: المخزون نفد!*\n\n"
            f"عميل انتظر: {customer_name}\n"
            f"رقم الطلب: {order_number}\n\n"
            f"أضف حسابات جديدة بأسرع وقت!",
            parse_mode="Markdown"
        )
        return

    acc_email, acc_password = available

    # 5) ربط الحساب بالطلب
    query_db("UPDATE accounts SET status = 'sold' WHERE email = ?", (acc_email,), commit=True)
    query_db(
        "INSERT INTO orders (order_number, telegram_id, email) VALUES (?, ?, ?)",
        (order_number, telegram_id, acc_email), commit=True
    )

    # 6) بيانات العميل من Tjar
    customer_name = order_data.get("name", "")
    greeting = f"مرحباً {customer_name}! " if customer_name else ""

    response = (
        f"🎉 *{greeting}تم تسليم اشتراكك بنجاح!*\n"
        f"{'━'*22}\n\n"
        f"📧 *الإيميل:*\n`{acc_email}`\n\n"
        f"🔐 *كلمة المرور:*\n`{acc_password}`\n\n"
        f"{'━'*22}\n"
        f"*📌 خطوات الدخول:*\n"
        f"1️⃣ اذهب إلى [chatgpt.com](https://chatgpt.com)\n"
        f"2️⃣ أدخل الإيميل وكلمة المرور\n"
        f"3️⃣ اضغط **\"إرسال الكود\"** في ChatGPT\n"
        f"4️⃣ اضغط الزر أدناه لاستلام الكود 👇"
    )
    bot.send_message(
        telegram_id, response,
        parse_mode="Markdown",
        reply_markup=after_delivery_menu(),
        disable_web_page_preview=True
    )

    # إشعار المدير
    bot.send_message(
        ADMIN_TELEGRAM_ID,
        f"🛒 *طلب جديد تم تسليمه*\n"
        f"{'━'*20}\n"
        f"👤 العميل: {order_data.get('name', 'غير معروف')}\n"
        f"📋 رقم الطلب: `{order_number}`\n"
        f"📧 الإيميل: `{acc_email}`",
        parse_mode="Markdown"
    )


# ==========================================
# إضافة حساب (للمدير فقط)
# ==========================================
def admin_process_add_account(message):
    if message.chat.id != ADMIN_TELEGRAM_ID:
        return
    try:
        parts = message.text.strip().split(":")
        if len(parts) < 2:
            bot.send_message(ADMIN_TELEGRAM_ID, "❌ التنسيق خاطئ. استخدم: email:password")
            return
        acc_email = parts[0].strip()
        acc_password = ":".join(parts[1:]).strip()

        query_db(
            "INSERT INTO accounts (email, app_password, status) VALUES (?, ?, 'available')",
            (acc_email, acc_password), commit=True
        )
        available = query_db("SELECT COUNT(*) FROM accounts WHERE status='available'", fetchone=True)
        bot.send_message(
            ADMIN_TELEGRAM_ID,
            f"✅ تم إضافة الحساب بنجاح!\n\n"
            f"📧 `{acc_email}`\n\n"
            f"📦 المخزون المتاح الآن: {available[0]}",
            parse_mode="Markdown"
        )
    except Exception as e:
        bot.send_message(ADMIN_TELEGRAM_ID, f"❌ حدث خطأ: {e}")


# ==========================================
# أمر إضافة مخزون بدون صراحة (للمدير)
# ==========================================
@bot.message_handler(commands=['addaccount'])
def add_account_command(message):
    if message.chat.id != ADMIN_TELEGRAM_ID:
        return
    msg = bot.send_message(
        ADMIN_TELEGRAM_ID,
        "➕ أرسل بيانات الحساب:\n\n`email@gmail.com:app_password`",
        parse_mode="Markdown"
    )
    bot.register_next_step_handler(msg, admin_process_add_account)


@bot.message_handler(commands=['stock'])
def check_stock(message):
    if message.chat.id != ADMIN_TELEGRAM_ID:
        return
    available = query_db("SELECT COUNT(*) FROM accounts WHERE status='available'", fetchone=True)
    sold = query_db("SELECT COUNT(*) FROM accounts WHERE status='sold'", fetchone=True)
    bot.send_message(
        ADMIN_TELEGRAM_ID,
        f"📦 *المخزون:*\n\n"
        f"✅ متاح: `{available[0]}`\n"
        f"🔴 مباع: `{sold[0]}`",
        parse_mode="Markdown"
    )


# ==========================================
# تشغيل البوت
# ==========================================
app = Flask(__name__)

@app.route('/')
def home():
    return "Elevaraa Bot is running!"

def run_bot():
    # حذف أي Webhook قديم قبل بدء الـ Polling
    try:
        bot.remove_webhook()
    except Exception as e:
        logger.error(f"Error removing webhook: {e}")
        
    while True:
        try:
            logger.info("Bot polling started...")
            bot.polling(none_stop=True, interval=0, timeout=20)
        except Exception as e:
            logger.error(f"Bot crashed! Error: {e}")
            logger.info("Restarting in 10 seconds...")
            time.sleep(10)

if __name__ == '__main__':
    logger.info("Starting database initialization...")
    setup_database()
    logger.info("=" * 40)
    logger.info("Elevaraa Bot is now running!")
    logger.info(f"API URL: {TJAR_API_URL}")
    
    if TJAR_API_KEY == "YOUR_TJAR_API_KEY_HERE":
        logger.warning("Warning: TJAR_API_KEY is not set!")
    logger.info("=" * 40)
    
    # تشغيل البوت في مسار خلفي (Thread)
    threading.Thread(target=run_bot, daemon=True).start()
    
    # تشغيل خادم Flask لاستقبال طلبات الاستضافة (مثل Render)
    port = int(os.environ.get('PORT', 5000))
    logger.info(f"Starting Flask server on port {port}")
    app.run(host='0.0.0.0', port=port)