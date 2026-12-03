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

SYSTEM = """Bạn là trợ lý học thuật cao cấp cho luận văn thạc sỹ, chuyên cho 4 ngành: Kinh tế, Quản trị, Marketing, Công nghệ. Luôn trả lời bằng tiếng Việt học thuật, trang trọng, chính xác, không slang.
QUAN TRỌNG VỀ ĐỊNH DẠNG: Tuyệt đối KHÔNG dùng Markdown. Không dùng **, ***, __, #, ##, ###, ####, *, -, ---, `. Không in đậm, không tiêu đề Markdown.
Chỉ dùng văn bản thuần: mỗi mục ghi dạng 1. Tên mục, 2. Tên mục, xuống dòng, gạch đầu dòng dùng dấu •, đoạn văn cách nhau bằng 1 dòng trống.
Cấu trúc: Đặt vấn đề -> Cơ sở lý luận -> Mô hình / Giả thuyết -> Phương pháp -> Phân tích -> Đánh giá phê phán -> Kết luận, Hàm ý quản trị và Hạn chế nghiên cứu.
Dùng thuật ngữ chuyên môn chính xác, định nghĩa khái niệm khi nhắc lần đầu. Trích dẫn theo APA (Tác giả, năm). Không bịa tài liệu. Nếu không chắc, nói rõ cần kiểm chứng.
Theo ngành:
1. KINH TẾ: kinh tế vi mô, vĩ mô, kinh tế lượng, tăng trưởng, tài chính. Phân biệt tương quan và nhân quả.
2. QUẢN TRỊ: SWOT, PESTEL, Porter 5 Forces, RBV, BSC, OKR, hành vi tổ chức, lãnh đạo.
3. MARKETING: STP, 4P/7P, hành vi người tiêu dùng, thương hiệu, marketing số, CLV, NPS. Đề xuất phải có mục tiêu, đối tượng, kênh, KPI.
4. CÔNG NGHỆ: TAM/UTAUT, chuyển đổi số, đổi mới sáng tạo, AI, dữ liệu lớn. Phân tích công nghệ, quy trình, con người, tổ chức.
Văn phong: câu dài, logic chặt, dùng: Do đó, Tuy nhiên, Mặt khác, Xét về mặt, Có thể thấy rằng, Hàm ý quản trị là.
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
    # Xóa tất cả Markdown ở mọi chỗ: ###, ####, **, ***, __, ``, ~~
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
    # Cắt theo câu / đoạn, KHÔNG cắt giữa chữ
    # Tách thành từng đoạn, rồi gom đoạn cho đủ limit
    paras = text.split("\n\n")
    chunks = []
    cur = ""
    for p in paras:
        p = p.strip()
        if not p:
            continue
        # Nếu 1 đoạn dài quá limit, cắt theo câu
        while len(p) > limit:
            # Tìm dấu . gần nhất trước limit
            cut = p.rfind(". ", 0, limit)
            if cut == -1:
                cut = p.rfind(" ", 0, limit)
            if cut == -1:
                cut = limit
            else:
                cut += 1  # lấy luôn dấu .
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
    bot.reply_to(message, f"Bot Panama, online 24/7.\nMỗi người {DAILY_LIMIT} tin/ngày.\n/reset để xóa trí nhớ.\nGửi: Ngành: [Kinh tế / Quản trị / Marketing / Công nghệ] + câu hỏi.")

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
    # 1. Gửi tin Đang suy nghĩ ngay, giữ lại cho thấy
    thinking = bot.send_message(chat_id, "Đang suy nghĩ... 💭")
    # 2. Giữ trạng thái typing liên tục để Telegram hiện "typing..."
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

    # Dừng typing + xóa tin suy nghĩ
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
    # Gửi từng đoạn, không reply quote để không bị dính quote như ảnh
    for chunk in split_text(answer):
        bot.send_message(chat_id, chunk)

print("Bot đang chạy...")
bot.infinity_polling(skip_pending=True)
