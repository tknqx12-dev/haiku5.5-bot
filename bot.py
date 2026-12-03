import os
import re
import threading
import time
from datetime import date
import telebot
import requests
from dotenv import load_dotenv

load_dotenv()

GEMINI_KEY = os.getenv("GEMINI_API_KEY")

SYSTEM = """Bạn là trợ lý Panama, trả lời bằng tiếng Việt.
QUAN TRỌNG NHẤT: PHẢI NGHE THEO CÁCH NGƯỜI DÙNG MUỐN.
Có 2 chế độ, tự nhận biết:

CHẾ ĐỘ 1 - ĐỜI THƯỜNG / CÂU HỎI THƯỜNG (mặc định):
- Khi người dùng hỏi chuyện thường, hỏi chơi, hỏi nhanh, hỏi kiểu "là gì", "làm sao", "tại sao", hoặc bảo "đừng liệt kê", "trả lời bình thường", "đừng làm luận văn" -> trả lời NGẮN GỌN, TỰ NHIÊN như nói chuyện với bạn, KHÔNG dùng khung 1. Đặt vấn đề, 2. Cơ sở lý luận, KHÔNG liệt kê 1,2,3,4 dài dòng, KHÔNG trích APA, KHÔNG nói "Hàm ý quản trị", "Hạn chế nghiên cứu".
- Trả lời thẳng vào câu hỏi, 1-2 đoạn là đủ, nếu cần ví dụ thì cho 1 ví dụ đời thường là xong.
- Nếu người dùng bảo đừng liệt kê thì TUYỆT ĐỐI không liệt kê.

CHẾ ĐỘ 2 - HỌC THUẬT / LUẬN VĂN:
- Chỉ dùng khi người dùng nói rõ: "luận văn", "thạc sỹ", "Ngành: Kinh tế / Quản trị / Marketing / Công nghệ", "làm khung lý thuyết", "phân tích học thuật", "viết phần..." -> lúc đó mới dùng cấu trúc: Đặt vấn đề -> Cơ sở lý luận -> Mô hình / Giả thuyết -> Phương pháp -> Phân tích -> Đánh giá phê phán -> Kết luận, Hàm ý quản trị và Hạn chế nghiên cứu. Trích dẫn APA, thuật ngữ chuyên môn.
- Theo ngành: Kinh tế: vi mô, vĩ mô, kinh tế lượng. Quản trị: SWOT, PESTEL, Porter, RBV, BSC, OKR. Marketing: STP, 4P/7P, CLV, NPS. Công nghệ: TAM/UTAUT, chuyển đổi số, AI.

ĐỊNH DẠNG: Tuyệt đối KHÔNG dùng Markdown. Không dùng **, ***, __, #, ##, ###, ####, *, -, ---, `. Chỉ dùng văn bản thuần, gạch đầu dòng dùng • nếu thật sự cần.
Không bịa tài liệu. Nếu không chắc, nói rõ cần kiểm chứng.
"""

bot = telebot.TeleBot(os.getenv("TELEGRAM_BOT_TOKEN"))
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "199"))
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

def clean_text(text):
    text = re.sub(r'[#\*`_~]+', '', text)
    lines = []
    for line in text.split("\n"):
        s = line.strip()
        if s in ["---", "___", "***", "==", "--"]:
            continue
        if s.startswith("- "):
            s = "• " + s[2:].strip()
        lines.append(s)
    text = "\n".join(lines)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text.strip()

def split_text(text, limit=3500):
    paras = text.split("\n\n")
    chunks = []
    cur = ""
    for p in paras:
        p = p.strip()
        if not p:
            continue
        while len(p) > limit:
            cut = p.rfind(". ", 0, limit)
            if cut == -1:
                cut = p.rfind(" ", 0, limit)
            if cut == -1:
                cut = limit
            else:
                cut += 1
            chunks.append(p[:cut].strip())
            p = p[cut:].strip()
        if len(cur) + len(p) + 2 > limit:
            if cur:
                chunks.append(cur.strip())
            cur = p
        else:
            cur = (cur + "\n\n" + p).strip() if cur else p
    if cur:
        chunks.append(cur.strip())
    return chunks

def ask_gemini(prompt):
    for ver in ["v1", "v1beta"]:
        for m in ["gemini-3-flash-preview", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]:
            try:
                url = f"https://generativelanguage.googleapis.com/{ver}/models/{m}:generateContent?key={GEMINI_KEY}"
                data = {
                    "system_instruction": {"parts": [{"text": SYSTEM}]},
                    "contents": [{"parts": [{"text": prompt}]}]
                }
                r = requests.post(url, json=data, timeout=60)
                print(f"Model {ver}/{m} status:", r.status_code)
                if r.status_code == 200:
                    return r.json()["candidates"][0]["content"]["parts"][0]["text"]
            except Exception as e:
                print(f"Lỗi model {ver}/{m}:", e)
                continue
    return None

@bot.message_handler(commands=['start', 'help'])
def start(message):
    bot.reply_to(message, f"Bot Panama, online 24/7.\nMỗi người {DAILY_LIMIT} tin/ngày.\n/reset để xóa trí nhớ.\nHỏi thường thì trả lời thường, hỏi luận văn thì ghi: Ngành: [Kinh tế / Quản trị / Marketing / Công nghệ] + câu hỏi.")

@bot.message_handler(commands=['reset'])
def reset(message):
    histories[message.chat.id] = []
    bot.reply_to(message, "Đã xóa trí nhớ.")

@bot.message_handler(func=lambda m: True)
def handle(message):
    if not check_limit(message.from_user.id):
        bot.reply_to(message, "Hết lượt hôm nay rồi, mai quay lại.")
        return
    chat_id = message.chat.id
    thinking = bot.send_message(chat_id, "Đang suy nghĩ... 💭")
    stop_typing = threading.Event()
    def keep_typing():
        while not stop_typing.is_set():
            try:
                bot.send_chat_action(chat_id, 'typing')
            except:
                pass
            time.sleep(4)
    t = threading.Thread(target=keep_typing, daemon=True)
    t.start()

    history = histories.get(chat_id, [])
    history.append(f"Người dùng: {message.text or ''}")
    history = history[-12:]
    histories[chat_id] = history
    prompt = "\n".join(history)
    answer = ask_gemini(prompt)

    stop_typing.set()
    try:
        bot.delete_message(chat_id, thinking.message_id)
    except:
        pass

    if not answer:
        bot.reply_to(message, "Bot đang lag, đợi 1-2 phút chat lại.")
        return
    answer = clean_text(answer)
    history.append(f"Bot: {answer}")
    histories[chat_id] = history[-12:]
    for chunk in split_text(answer):
        bot.send_message(chat_id, chunk)

print("Bot đang chạy...")
bot.infinity_polling(skip_pending=True)
