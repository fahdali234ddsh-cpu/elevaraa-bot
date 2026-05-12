# 📘 دليل مشروع Elevaraa Bot — الشرح الكامل والمفصّل

> **آخر تحديث:** مايو 2026  
> **الملف الرئيسي:** `elevaraa_bot.py`  
> **قاعدة البيانات:** `elevaraa_store.db`  
> **ملف التشغيل:** `start_bot.bat`

---

## 🌟 الفكرة العامة للمشروع

مشروع **Elevaraa Bot** هو نظام أتمتة متكامل لبيع اشتراكات ChatGPT Plus بشكل تلقائي بالكامل عبر تيليجرام.

### المشكلة التي يحلّها:
عندما يشتري عميل اشتراك ChatGPT من متجرك على **elevaraa.net** (المبني على Tjar.sa)، يحتاج:
1. إيميل وكلمة مرور لحساب ChatGPT
2. كود OTP (رمز الدخول لمرة واحدة) يصل للإيميل

بدون البوت → أنت تفعل هذا **يدوياً** لكل عميل على مدار الساعة.  
مع البوت → **كل شيء يحدث تلقائياً 24/7** بدون تدخل منك.

---

## 🏗️ مكونات المشروع

```
bot/
├── elevaraa_bot.py       ← ✅ الملف الرئيسي (قلب المشروع)
├── elevaraa_store.db     ← ✅ قاعدة البيانات المحلية (SQLite)
├── start_bot.bat         ← ✅ ملف تشغيل البوت بنقرة مزدوجة
└── PROJECT_GUIDE.md      ← ✅ هذا الملف (الشرح الكامل)
```

---

## ⚙️ الإعدادات الرئيسية في `elevaraa_bot.py`

| المتغير | القيمة | الوصف |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | `8678400280:AAE...` | مفتاح بوت تيليجرام |
| `TJAR_API_KEY` | `eyJ0eXAiOi...` | مفتاح API لمتجر elevaraa.net |
| `TJAR_API_URL` | `https://elevaraa.net/api/core/v1` | رابط API المتجر |
| `ADMIN_TELEGRAM_ID` | `7520110958` | معرّفك على تيليجرام (لوحة التحكم) |
| `SUPPORT_USERNAME` | `@ElevaraaSupport` | يوزر الدعم الفني |
| `DEFAULT_IMAP_SERVER` | `outlook.office365.com` | خادم البريد الافتراضي |

---

## 🗄️ قاعدة البيانات (SQLite)

قاعدة البيانات تحتوي على **3 جداول**:

### جدول `accounts` — مخزون الحسابات
```sql
id          INTEGER  -- رقم تسلسلي
email       TEXT     -- الإيميل (مثل: elevaraa1@outlook.com)
app_password TEXT    -- كلمة مرور التطبيق (App Password)
status      TEXT     -- 'available' (متاح) أو 'sold' (مباع)
```

### جدول `orders` — سجل الطلبات المنفّذة
```sql
order_number TEXT    -- رقم الطلب من elevaraa.net
telegram_id  INTEGER -- معرّف العميل على تيليجرام
email        TEXT    -- الإيميل الذي سُلِّم لهذا الطلب
delivery_date TIMESTAMP -- وقت التسليم
```

### جدول `customers` — سجل العملاء
```sql
telegram_id INTEGER  -- معرّف العميل
username    TEXT     -- يوزره على تيليجرام
```

---

## 🔄 رحلة العميل الكاملة (خطوة بخطوة)

```
[العميل يدفع في elevaraa.net]
           ↓
[يحصل على رقم طلب مثل: 262003]
           ↓
[يفتح بوت تيليجرام ويضغط /start]
           ↓
[يختار "📦 استلام اشتراك ChatGPT"]
           ↓
[يرسل رقم الطلب للبوت]
           ↓
[البوت يتصل بـ Tjar API ويتحقق:]
  ✓ هل الطلب موجود؟
  ✓ هل الدفع مكتمل (payment_status = success)؟
  ✓ هل سبق تسليمه لعميل آخر؟
           ↓
[البوت يسحب حساباً من جدول accounts]
           ↓
[يُعطي العميل: الإيميل + كلمة المرور]
           ↓
[العميل يذهب لـ chatgpt.com ويضغط "إرسال الكود"]
           ↓
[يعود للبوت ويضغط "🔑 استلام كود OTP"]
           ↓
[البوت يتصل بإيميل Outlook عبر IMAP]
[يجلب آخر رسالة من noreply@openai.com]
[يستخرج الكود الستة أرقام بـ Regex]
           ↓
[يرسل الكود للعميل ✅]
```

---

## 📧 كيف يعمل نظام الإيميل (IMAP/POP3)

البوت يدعم **نوعين** من الإيميلات:

### 1. Outlook / Gmail (IMAP)
يُستخدم لـ:
- `@outlook.com` → خادم: `outlook.office365.com:993`
- `@hotmail.com` → خادم: `outlook.office365.com:993`
- `@live.com` → خادم: `outlook.office365.com:993`
- `@gmail.com` → خادم: `imap.gmail.com:993`

**آلية العمل:**
```python
def get_imap_server(email):
    # يكتشف الخادم تلقائياً من نطاق الإيميل
```

### 2. InstAddr / kuku.lu (POP3)
يُستخدم لـ: `@nemomo.org`, `@newaddr.com`, `@ak.gy`, `@mepo.uk`...  
خادم POP3: `pop3.kuku.lu:995`

---

## 🔑 كيفية تهيئة حساب Outlook للبوت

### الخطوة 1: إنشاء إيميل Outlook
1. اذهب لـ [outlook.com](https://outlook.com)
2. أنشئ حساباً جديداً (مثل: `elevaraa_store1@outlook.com`)

### الخطوة 2: فعّل التحقق بخطوتين
1. اذهب لـ [account.microsoft.com/security](https://account.microsoft.com/security)
2. فعّل **"Two-step verification"**

### الخطوة 3: أنشئ App Password
1. في نفس صفحة الأمان
2. اختر **"App passwords"**
3. أنشئ كلمة مرور جديدة
4. **انسخها** (16 حرف)

### الخطوة 4: فعّل IMAP
1. في Outlook.com → الإعدادات
2. ابحث عن **"Mail → Sync email"**
3. فعّل **"Let devices and apps use IMAP"**

### الخطوة 5: أضفه للبوت
```
/addaccount
elevaraa_store1@outlook.com:abcdefghijklmnop
```

---

## 🛒 إعداد Tjar API

### كيف يتحقق البوت من الطلبات:
```
GET https://elevaraa.net/api/core/v1/orders/{order_id}
Authorization: Bearer {TJAR_API_KEY}
```

### منطق رقم الطلب:
الموقع يعرض للعميل: `262003`  
لكن API يقبل: `2003` (بدون الـ prefix `26`)  
البوت يجرب الرقمين تلقائياً.

### حالات الدفع المقبولة:
```python
["paid", "completed", "success", "مدفوع"]
```

---

## 👨‍💼 أوامر المدير

| الأمر | الوظيفة |
|---|---|
| `/admin` | لوحة التحكم الرئيسية (إحصائيات المخزون والطلبات) |
| `/addaccount` | إضافة حساب جديد للمخزون |
| `/stock` | عرض عدد الحسابات المتاحة والمباعة |

> ⚠️ هذه الأوامر تعمل **فقط** مع المدير (Telegram ID: `7520110958`)

---

## 🚀 تشغيل البوت

### الطريقة 1: نقرة مزدوجة
انقر مرتين على **`start_bot.bat`**

### الطريقة 2: Terminal
```powershell
cd C:\Users\MU\Desktop\bot
python elevaraa_bot.py
```

### ماذا يحدث عند التشغيل:
1. يُهيّئ قاعدة البيانات (إنشاء الجداول إذا لم تكن موجودة)
2. يحذف أي Webhook قديم
3. يبدأ الـ Polling (الاستماع للرسائل)
4. في حالة انقطاع → يعيد التشغيل تلقائياً بعد 5 ثوانٍ

---

## 🔧 الدالات الرئيسية في الكود

| الدالة | الوظيفة |
|---|---|
| `setup_database()` | إنشاء جداول DB إذا لم تكن موجودة |
| `query_db()` | تنفيذ استعلامات SQL |
| `verify_order_from_tjar()` | التحقق من الطلب عبر Tjar API |
| `is_order_paid()` | فحص حالة الدفع |
| `get_imap_server()` | اكتشاف خادم IMAP تلقائياً |
| `fetch_openai_otp()` | جلب كود OTP من الإيميل |
| `parse_email_for_otp()` | تحليل محتوى الرسالة واستخراج الكود |
| `process_order_number()` | المنطق الرئيسي لتسليم الحساب |
| `admin_process_add_account()` | إضافة حساب جديد للمخزون |

---

## ⚠️ أخطاء شائعة وحلولها

| الخطأ | السبب | الحل |
|---|---|---|
| `Error 409: Conflict` | البوت يعمل مرتين | أوقف كل عمليات Python وأعد التشغيل |
| `IMAP login failed` | كلمة مرور خاطئة | تأكد من استخدام App Password وليس كلمة المرور العادية |
| `Order not found` | رقم الطلب خاطئ | تأكد من رقم الطلب في elevaraa.net |
| `المخزون فارغ` | لا حسابات متاحة | أضف حسابات جديدة عبر `/addaccount` |
| `payment_status != success` | الدفع لم يكتمل | انتظر دقيقتين وأعد المحاولة |

---

## 📊 حالة المخزون الحالية

تحقق من المخزون بأي وقت عبر:
```
/stock  (في تيليجرام)
```
أو:
```
/admin  (للإحصائيات الكاملة)
```

---

*تم إنشاء هذا الدليل بتاريخ مايو 2026 — مشروع Elevaraa Bot*
