import os
import psycopg2
from flask import Flask, request, render_template, redirect, url_for, flash
import requests
import google.generativeai as genai
from telegram import Update, Bot

app = Flask(__name__)
app.secret_key = 'yek-ser-rest-shodde'  # بعداً عوضش کن

# ========== اتصال به دیتابیس PostgreSQL ==========
def get_db_connection():
    conn = psycopg2.connect(
        host=os.environ.get('DB_HOST', 'localhost'),
        database=os.environ.get('DB_NAME', 'jiran'),
        user=os.environ.get('DB_USER', 'postgres'),
        password=os.environ.get('DB_PASS', '')
    )
    return conn

# ایجاد جدول ذخیره ربات‌ها
def init_db():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS bots (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            token TEXT UNIQUE NOT NULL,
            gemini_key TEXT NOT NULL,
            system_prompt TEXT,
            welcome_message TEXT,
            owner_id TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    cur.close()
    conn.close()

init_db()

# ========== صفحه اصلی ==========
@app.route('/')
def index():
    return render_template('index.html')

# ========== دریافت اطلاعات و ساخت ربات ==========
@app.route('/create-bot', methods=['POST'])
def create_bot():
    bot_name = request.form['bot_name']
    token = request.form['token']
    gemini_key = request.form['gemini_key']
    system_prompt = request.form.get('system_prompt', '')
    welcome = request.form.get('welcome_message', 'سلام! من ربات هوشمند شما هستم.')

    # اعتبارسنجی توکن
    try:
        bot = Bot(token)
        bot_info = bot.get_me()
    except Exception as e:
        flash('توکن نامعتبر است!')
        return redirect(url_for('index'))

    # ذخیره در دیتابیس
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute('''
            INSERT INTO bots (name, token, gemini_key, system_prompt, welcome_message, owner_id)
            VALUES (%s, %s, %s, %s, %s, %s)
        ''', (bot_name, token, gemini_key, system_prompt, welcome, str(bot_info.id)))
        conn.commit()
    except Exception as e:
        flash('این توکن قبلاً ثبت شده!')
        return redirect(url_for('index'))
    finally:
        cur.close()
        conn.close()

    # تنظیم وب‌هوک
    webhook_url = f"https://{request.host}/webhook/{token}"
    requests.get(f"https://api.telegram.org/bot{token}/setWebhook?url={webhook_url}")

    flash(f'ربات {bot_info.first_name} با موفقیت ساخته شد!')
    return redirect(url_for('index'))

# ========== وب‌هوک همه ربات‌ها ==========
@app.route('/webhook/<token>', methods=['POST'])
def webhook(token):
    # دریافت به‌روزرسانی از تلگرام
    update = Update.de_json(request.get_json(), Bot(token))
    
    # اطلاعات ربات رو از دیتابیس بگیر
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute('SELECT gemini_key, system_prompt, welcome_message FROM bots WHERE token = %s', (token,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    
    if not row:
        return 'OK', 200
    
    gemini_key, system_prompt, welcome = row
    
    # تنظیم Gemini
    genai.configure(api_key=gemini_key)
    model = genai.GenerativeModel('gemini-pro')
    
    # پردازش پیام
    if update.message and update.message.text:
        chat_id = update.message.chat.id
        user_text = update.message.text
        
        if user_text == '/start':
            send_message(token, chat_id, welcome)
            return 'OK', 200
        
        prompt = f"{system_prompt}\n\nکاربر: {user_text}\nدستیار:"
        response = model.generate_content(prompt)
        bot_reply = response.text
        
        # اضافه کردن برند
        bot_reply += "\n\n🤖 ساخته شده توسط سایت جیران"
        
        send_message(token, chat_id, bot_reply)
    
    return 'OK', 200

def send_message(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {'chat_id': chat_id, 'text': text}
    requests.post(url, json=payload)

if __name__ == '__main__':
    app.run(debug=True)
