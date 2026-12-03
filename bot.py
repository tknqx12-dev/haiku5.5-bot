import os
from datetime import date
import telebot
from duckai import DuckAI
from dotenv import load_dotenv

load_dotenv()

bot = telebot.TeleBot(os.getenv("TELEGRAM_BOT_TOKEN"))

ALLOWED_IDS = set(int(x) for x in os.getenv("ALLOWED_IDS", "").split(",") if x.strip())
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "150"))
MODEL = os.getenv("MODEL", "claude-haiku-5-5")

histories = {}
usage = {}

def check_limit(user_id):
    today = str(date.today())
    u = usage.get(user_id, {"date": today, "count": 0})
    if u["date"] != today:
        u = {"date": today, "count": 0}
    if u["count"] >= DAILY_LIMIT:
        return False
    u["count"] += 1
    usage[user_id] = u
    return True

def split_text(text, limit=4000):
    return [text[i:i+limit] for i in range(0, len(text), limit)]

def ask_duckai(history):
    last_msg = history[-1]["content"]
    try:
        return DuckAI().chat(last_msg, model=MODEL)
    except Exception:
        return DuckAI().chat(last_msg, model="claude-3-haiku")

@bot.message_handler(commands=['myid'])
def myid(message):
    bot.reply_to(message, f"ID của m là: {message.from_user.id}")

@bot.message_handler(commands=['start', 'help'])
def start(message):
    if message.from_user.id not in ALLOWED_IDS:
        bot.reply_to(message, f"Bot riêng, ID của m là: {message.from_user.id}, copy số này để add.")
        return
    bot.reply_to(message, f"Bot Panama, online 24/7.\nMỗi người {DAILY_LIMIT} tin/ngày.\n/reset để xóa trí nhớ.")

@bot.message_handler(commands=['reset'])
def reset(message):
    histories[message.chat.id] = []
    bot.reply_to(message, "Đã xóa trí nhớ.")

@bot.message_handler(func=lambda m: True)
def handle(message):
    if message.from_user.id not in ALLOWED_IDS:
        return
    if not check_limit(message.from_user.id):
        bot.reply_to(message, "Hết lượt hôm nay rồi, mai quay lại.")
        return
    chat_id = message.chat.id
    history = histories.get(chat_id, [])
    history.append({"role": "user", "content": message.text or ""})
    history = history[-12:]
    histories[chat_id] = history
    try:
        answer = ask_duckai(history)
        history.append({"role": "assistant", "content": answer})
        histories[chat_id] = history[-12:]
        for chunk in split_text(answer):
            bot.reply_to(message, chunk)
    except Exception as e:
        print("Lỗi:", e)
        bot.reply_to(message, "Duck.ai đang lag, đợi 1-2 phút chat lại.")

print("Bot duck.ai đang chạy...")
bot.infinity_polling()
