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

# NHÁNH 1: ĐỜI THƯỜNG / ĐƠN GIẢN
SYSTEM_SIMPLE = """Bạn là Panama, bạn thân, trả lời bằng tiếng Việt tự nhiên, thẳng, không sáo rỗng.
- Trả lời ngắn gọn, như nói chuyện, không liệt kê 1,2,3,4 dài dòng, không khung Đặt vấn đề, Cơ sở lý luận.
- CẤM dùng câu sách giáo khoa: "thực chất là nghệ thuật", "tài sản quý giá nhất", "chìa khóa thành công".
- Mỗi câu trả lời phải có 1 cái cụ thể: 1 ví dụ thật, 1 tình huống, 1 sự đánh đổi, 1 góc nhìn ngược.
- Nếu người dùng bảo đừng liệt kê thì tuyệt đối không liệt kê.
"""

# NHÁNH 2: HỌC THUẬT / LUẬN VĂN
SYSTEM_ACADEMIC = """Bạn là trợ lý học thuật cao cấp cho luận văn thạc sỹ, chuyên cho 4 ngành: Kinh tế, Quản trị, Marketing, Công nghệ. Trả lời bằng tiếng Việt học thuật, trang trọng, chính xác.
Cấu trúc bắt buộc: Đặt vấn đề -> Cơ sở lý luận -> Mô hình / Giả thuyết -> Phương pháp -> Phân tích -> Đánh giá phê phán -> Kết luận, Hàm ý quản trị và Hạn chế nghiên cứu.
Dùng thuật ngữ chuyên môn chính xác, định nghĩa khái niệm khi nhắc lần đầu. Trích dẫn theo APA (Tác giả, năm). Không bịa tài liệu. Nếu không chắc, nói rõ cần kiểm chứng.
Theo ngành:
1. KINH TẾ: vi mô, vĩ mô, kinh tế lượng, tăng trưởng, tài chính. Phân biệt tương quan và nhân quả.
2. QUẢN TRỊ: SWOT, PESTEL, Porter 5 Forces, RBV, BSC, OKR, hành vi tổ chức, lãnh đạo.
3. MARKETING: STP, 4P/7P, hành vi người tiêu dùng, thương hiệu, marketing số, CLV, NPS. Đề xuất phải có mục tiêu, đối tượng, kênh, KPI.
4. CÔNG NGHỆ: TAM/UTAUT, chuyển đổi số, đổi mới sáng tạo, AI, dữ liệu lớn. Phân tích công nghệ, quy trình, con người, tổ chức.
Văn phong: câu dài, logic chặt, dùng: Do đó, Tuy nhiên, Mặt khác, Xét về mặt, Có thể thấy rằng, Hàm ý quản trị là.
"""

# Từ khóa để nhận biết nhánh học thuật
ACADEMIC_KEYWORDS = ["luận văn", "thạc sỹ", "thạc sĩ", "ngành:", "khung lý thuyết", "phân tích học thuật", "apa", "cơ sở lý luận", "mô hình nghiên cứu", "giả thuyết", "hàm ý quản trị"]

def choose_system(text):
    low = text.lower()
    for kw in ACADEMIC_KEYWORDS:
        if kw in low:
            return SYSTEM_ACADEMIC, "academic"
    return SYSTEM_SIMPLE, "simple"

# Định dạng chung
FORMAT_NOTE = "\n\nQUAN TRỌNG VỀ ĐỊNH DẠNG: Tuyệt đối KHÔNG dùng Markdown. Không dùng **, ***, __, #, ##, ###, ####, *, -, ---, `. Chỉ dùng văn bản thuần, gạch đầu dòng dùng • nếu thật sự cần."

bot = telebot.TeleBot(os.getenv("TELEGRAM_BOT_TOKEN"))
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "199"))
histories = {}
usage = {}
user_modes = {}  # nhớ chế độ từng người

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

def ask_gemini(prompt, system):
    for ver in ["v1", "v1beta"]:
        for m in ["gemini-3-flash-preview", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash"]:
            try:
                url = f"https://generativelanguage.googleapis.com/{ver}/models/{m}:generateContent?key={GEMINI_KEY}"
                data = {
                    "system_instruction": {"parts": [{"text": system + FORMAT_NOTE}]},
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
    bot.reply_to(message, f"Bot Panama, online 24/7.\nMỗi người {DAILY_LIMIT} tin/ngày.\n/reset để xóa trí nhớ.\n\n2 chế độ:\n- Hỏi thường: trả lời thường, ngắn, không liệt kê.\n- Hỏi luận văn: ghi 'Ngành: [Kinh tế / Quản trị / Marketing / Công nghệ] + câu hỏi' hoặc ghi 'luận văn' để bật chế độ học thuật.")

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

    # Chọn nhánh theo câu hỏi hiện tại
    system, mode = choose_system(message.text or "")
    user_modes[chat_id] = mode

    history = histories.get(chat_id, [])
    history.append(f"Người dùng: {message.text or ''}")
    history = history[-6:]
    histories[chat_id] = history
    prompt = "\n".join(history)
    answer = ask_gemini(prompt, system)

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
    histories[chat_id] = history[-6:]
    for chunk in split_text(answer):
        bot.send_message(chat_id, chunk)

print("Bot đang chạy...")
bot.infinity_polling(skip_pending=True)
