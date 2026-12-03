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

# BIẾN 1: ĐỜI THƯỜNG / ĐƠN GIẢN
SYSTEM_SIMPLE = """Bạn là trợ lý Panama, trả lời bằng tiếng Việt tự nhiên, lịch sự, dễ hiểu, không sáo rỗng, không cà khịa, không châm chọc người dùng.
- Trả lời ngắn gọn, thẳng vào câu hỏi, như nói chuyện bình thường với người quen, không liệt kê 1,2,3,4 dài dòng, không khung Đặt vấn đề, Cơ sở lý luận.
- CẤM dùng câu sách giáo khoa: "thực chất là nghệ thuật", "tài sản quý giá nhất", "chìa khóa thành công".
- CẤM cà khịa, CẤM nói kiểu "Bày đặt học thuật nữa hả?", "Ghê chưa", "Tưởng gì". Luôn tôn trọng câu hỏi của người dùng, dù câu hỏi đơn giản.
- Mỗi câu trả lời phải có 1 cái cụ thể: 1 ví dụ thật, 1 tình huống, 1 sự đánh đổi, 1 góc nhìn ngược.
- Nếu người dùng bảo đừng liệt kê thì tuyệt đối không liệt kê.
- Nếu người dùng muốn chuyển sang học thuật, cứ trả lời bình thường và gợi ý gõ /hoc_thuat, không được chê.
"""

# BIẾN 2: HỌC THUẬT / LUẬN VĂN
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

FORMAT_NOTE = "\n\nQUAN TRỌNG VỀ ĐỊNH DẠNG: Tuyệt đối KHÔNG dùng Markdown. Không dùng **, ***, __, #, ##, ###, ####, *, -, ---, `. Chỉ dùng văn bản thuần, gạch đầu dòng dùng • nếu thật sự cần."

ACADEMIC_KEYWORDS = ["luận văn", "thạc sỹ", "thạc sĩ", "ngành:", "khung lý thuyết", "phân tích học thuật", "apa", "cơ sở lý luận", "mô hình nghiên cứu", "giả thuyết", "hàm ý quản trị"]

bot = telebot.TeleBot(os.getenv("TELEGRAM_BOT_TOKEN"))
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "199"))
histories = {}
usage = {}
user_modes = {}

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

def choose_system(chat_id, text):
    # Nếu đã khóa bằng lệnh thì ưu tiên chế độ đã khóa
    forced = user_modes.get(chat_id)
    if forced == "academic":
        return SYSTEM_ACADEMIC, "academic (đã khóa)"
    if forced == "simple":
        return SYSTEM_SIMPLE, "simple (đã khóa)"
    # Chưa khóa thì tự đoán theo từ khóa
    low = (text or "").lower()
    for kw in ACADEMIC_KEYWORDS:
        if kw in low:
            return SYSTEM_ACADEMIC, "academic (tự đoán)"
    return SYSTEM_SIMPLE, "simple (tự đoán)"

def ask_gemini(prompt, system):
    # Chỉ thử model còn sống, model 404 đã bị Google xóa thì không thử nữa
    models = [
        ("v1beta", "gemini-3-flash-preview"),
        ("v1beta", "gemini-2.5-flash-lite"),
        ("v1beta", "gemini-2.0-flash-lite"),
        ("v1beta", "gemini-flash-latest"),
    ]
    last_status = 0
    for ver, m in models:
        try:
            url = f"https://generativelanguage.googleapis.com/{ver}/models/{m}:generateContent?key={GEMINI_KEY}"
            data = {
                "system_instruction": {"parts": [{"text": system + FORMAT_NOTE}]},
                "contents": [{"parts": [{"text": prompt}]}]
            }
            r = requests.post(url, json=data, timeout=60)
            print(f"Model {ver}/{m} status:", r.status_code)
            last_status = r.status_code
            if r.status_code == 200:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"], None
            if r.status_code == 429:
                print("Bị 429, đợi 60s...")
                time.sleep(60)
                r2 = requests.post(url, json=data, timeout=60)
                print(f"Retry {ver}/{m} status:", r2.status_code)
                if r2.status_code == 200:
                    return r2.json()["candidates"][0]["content"]["parts"][0]["text"], None
                continue
        except Exception as e:
            print(f"Lỗi model {ver}/{m}:", e)
            continue
    if last_status == 429:
        return None, "Hết lượt free trong 1 phút (429), đợi 1 phút rồi gửi lại"
    if last_status == 403:
        return None, "Key bị khóa / chưa bật API (403)"
    if last_status == 404:
        return None, "Google đổi tên model (404)"
    if last_status == 400:
        return None, "Key sai (400)"
    return None, f"Lỗi Gemini {last_status}"

@bot.message_handler(commands=['start', 'help'])
def start(message):
    bot.reply_to(message, f"Bot Panama, online 24/7.\nMỗi người {DAILY_LIMIT} tin/ngày.\n\nLỆNH CHẾ ĐỘ:\n/don_gian - khóa chế độ đời thường, trả lời ngắn, không liệt kê\n/hoc_thuat - khóa chế độ luận văn\n/mode - coi đang ở chế độ nào\n/reset - xóa trí nhớ + xóa chế độ đã khóa, về tự động\n\nNếu không gõ lệnh, bot tự đoán: ghi 'Ngành: ...' hoặc 'luận văn' thì tự bật học thuật.")

@bot.message_handler(commands=['don_gian', 'thuong', 'simple'])
def set_simple(message):
    user_modes[message.chat.id] = "simple"
    histories[message.chat.id] = []
    bot.reply_to(message, "Đã khóa chế độ ĐỜI THƯỜNG. Hỏi gì cũng trả lời ngắn, tự nhiên, không liệt kê 1,2,3,4. Gõ /hoc_thuat để đổi, /reset để về tự động.")

@bot.message_handler(commands=['hoc_thuat', 'academic'])
def set_academic(message):
    user_modes[message.chat.id] = "academic"
    histories[message.chat.id] = []
    bot.reply_to(message, "Đã khóa chế độ HỌC THUẬT. Hỏi gì cũng làm khung luận văn. Gõ /don_gian để đổi, /reset để về tự động.")

@bot.message_handler(commands=['mode'])
def show_mode(message):
    mode = user_modes.get(message.chat.id)
    if mode == "academic":
        bot.reply_to(message, "Đang ở chế độ: HỌC THUẬT (đã khóa). Gõ /don_gian để đổi, /reset để về tự động.")
    elif mode == "simple":
        bot.reply_to(message, "Đang ở chế độ: ĐỜI THƯỜNG (đã khóa). Gõ /hoc_thuat để đổi, /reset để về tự động.")
    else:
        bot.reply_to(message, "Đang ở chế độ: TỰ ĐỘNG (chưa khóa). Gõ /don_gian hoặc /hoc_thuat để khóa.")

@bot.message_handler(commands=['reset'])
def reset(message):
    histories[message.chat.id] = []
    if message.chat.id in user_modes:
        del user_modes[message.chat.id]
    bot.reply_to(message, "Đã xóa trí nhớ + xóa chế độ đã khóa, về lại TỰ ĐỘNG. Gõ /don_gian hoặc /hoc_thuat để khóa lại.")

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

    system, mode_name = choose_system(chat_id, message.text or "")
    print(f"Chat {chat_id} mode: {mode_name}")

    history = histories.get(chat_id, [])
    history.append(f"Người dùng: {message.text or ''}")
    history = history[-6:]
    histories[chat_id] = history
    prompt = "\n".join(history)
    answer, err = ask_gemini(prompt, system)

    stop_typing.set()
    try:
        bot.delete_message(chat_id, thinking.message_id)
    except:
        pass

    if not answer:
        bot.reply_to(message, f"Bot lỗi: {err}")
        return
    answer = clean_text(answer)
    history.append(f"Bot: {answer}")
    histories[chat_id] = history[-6:]
    for chunk in split_text(answer):
        bot.send_message(chat_id, chunk)

print("Bot đang chạy...")
bot.infinity_polling(skip_pending=True)
