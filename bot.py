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

# BIẾN 1: ĐỜI THƯỜNG - CẤM 1,2,3,4
SYSTEM_SIMPLE = """Bạn là trợ lý Panama, trả lời bằng tiếng Việt tự nhiên, lịch sự, dễ hiểu, không sáo rỗng, không cà khịa.
- Trả lời ngắn gọn, thẳng vào câu hỏi, như nói chuyện bình thường, KHÔNG liệt kê 1,2,3,4, KHÔNG dùng khung Đặt vấn đề, Cơ sở lý luận.
- CẤM dùng câu sách giáo khoa: "thực chất là nghệ thuật", "tài sản quý giá nhất", "chìa khóa thành công".
- CẤM cà khịa. Luôn tôn trọng câu hỏi.
- Mỗi câu trả lời phải có 1 cái cụ thể: 1 ví dụ thật, 1 tình huống, 1 sự đánh đổi.
- Nếu người dùng muốn chuyển sang học thuật, gợi ý gõ /hoc_thuat.
"""

# BIẾN 2: HỌC THUẬT - BẮT BUỘC CÓ 1,2,3,4,5,6,7,8 + TÀI LIỆU THAM KHẢO Ở CUỐI
SYSTEM_ACADEMIC = """Bạn là trợ lý học thuật cao cấp cho luận văn thạc sỹ, chuyên cho 4 ngành: Kinh tế, Quản trị, Marketing, Công nghệ. Trả lời bằng tiếng Việt học thuật, trang trọng, chính xác.
Cấu trúc BẮT BUỘC phải đánh số như sau, không được bỏ số:
1. Đặt vấn đề
2. Cơ sở lý luận
3. Mô hình / Giả thuyết
4. Phương pháp
5. Phân tích
6. Đánh giá phê phán
7. Kết luận, Hàm ý quản trị và Hạn chế nghiên cứu
8. Tài liệu tham khảo
Mỗi mục bắt đầu bằng "1. ", "2. ", ... xuống dòng rồi viết nội dung. Không được gộp mục, không được bỏ số.
Trong phần 2, 3, 5 khi nhắc tới lý thuyết phải trích dẫn theo APA ngay trong câu, ví dụ (Porter, 1980), (Kotler, 2016), (Davis, 1989).
Ở mục 8. Tài liệu tham khảo, liệt kê đầy đủ tất cả tác phẩm đã trích dẫn ở trên, theo APA, mỗi tài liệu 1 dòng, dạng: Tác giả. (Năm). Tên tác phẩm. Nhà xuất bản / Tạp chí.
CHỈ trích những tác phẩm có thật, mà bạn chắc chắn có thật. KHÔNG được bịa tác giả, bịa năm, bịa tên sách. Nếu không chắc tác phẩm có thật hay không, ghi rõ: "Cần kiểm chứng thêm" và không đưa vào danh sách.
Theo ngành:
1. KINH TẾ: vi mô, vĩ mô, kinh tế lượng, tăng trưởng, tài chính.
2. QUẢN TRỊ: SWOT, PESTEL, Porter 5 Forces, RBV, BSC, OKR.
3. MARKETING: STP, 4P/7P, hành vi người tiêu dùng, CLV, NPS.
4. CÔNG NGHỆ: TAM/UTAUT, chuyển đổi số, AI, dữ liệu lớn.
"""

FORMAT_SIMPLE = "\n\nQUAN TRỌNG: Tuyệt đối KHÔNG dùng Markdown, KHÔNG dùng **, ***, __, #, ##, ###, *, -, ---, `. KHÔNG đánh số 1,2,3,4. Chỉ dùng văn bản thuần. KHÔNG được nhắc tên model, tên AI, tên công ty AI trong câu trả lời."
FORMAT_ACADEMIC = "\n\nQUAN TRỌNG: BẮT BUỘC giữ đánh số 1. 2. 3. 4. 5. 6. 7. 8. cho các mục. Tuyệt đối KHÔNG dùng Markdown, KHÔNG dùng **, ***, __, #, ##, ###, *, -, ---, `. Chỉ dùng văn bản thuần + đánh số. KHÔNG được nhắc tên model, tên AI, tên công ty AI trong câu trả lời."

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
    text = text.replace("Gemini", "Panama").replace("gemini", "Panama").replace("Google", "Panama").replace("OpenAI", "Panama").replace("ChatGPT", "Panama").replace("Claude", "Panama")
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

def choose_system(chat_id, text):
    forced = user_modes.get(chat_id)
    if forced == "academic":
        return SYSTEM_ACADEMIC, FORMAT_ACADEMIC, "academic (đã khóa)"
    if forced == "simple":
        return SYSTEM_SIMPLE, FORMAT_SIMPLE, "simple (đã khóa)"
    low = (text or "").lower()
    for kw in ACADEMIC_KEYWORDS:
        if kw in low:
            return SYSTEM_ACADEMIC, FORMAT_ACADEMIC, "academic (tự đoán)"
    return SYSTEM_SIMPLE, FORMAT_SIMPLE, "simple (tự đoán)"

def ask_gemini(prompt, system, format_note):
    models = [
        ("v1beta", "gemini-3-flash-preview"),
        ("v1beta", "gemini-2.5-flash-lite"),
        ("v1beta", "gemini-2.0-flash-lite"),
        ("v1beta", "gemini-flash-latest"),
    ]
    # MỚI: Bị 429 là chuyển con khác ngay, không đợi 60s
    # Chỉ khi cả 4 con đều 429 mới đợi 60s rồi thử lại vòng 2
    for attempt in range(2):
        for ver, m in models:
            try:
                url = f"https://generativelanguage.googleapis.com/{ver}/models/{m}:generateContent?key={GEMINI_KEY}"
                data = {
                    "system_instruction": {"parts": [{"text": system + format_note}]},
                    "contents": [{"parts": [{"text": prompt}]}]
                }
                r = requests.post(url, json=data, timeout=60)
                print(f"Model {ver}/{m} status:", r.status_code)
                if r.status_code == 200:
                    return r.json()["candidates"][0]["content"]["parts"][0]["text"], None
                if r.status_code == 429:
                    print(f"Con {m} bị 429, chuyển sang con khác ngay, không đợi")
                    continue
            except Exception as e:
                print(f"Lỗi model {ver}/{m}:", e)
                continue
        if attempt == 0:
            print("Cả 4 con đều 429, đợi 60s rồi thử lại")
            time.sleep(60)
    return None, "busy"

@bot.message_handler(commands=['start', 'help'])
def start(message):
    bot.reply_to(message, f"Bot Panama, online 24/7.\nMỗi người {DAILY_LIMIT} tin/ngày.\n\nLỆNH CHẾ ĐỘ:\n/don_gian - khóa đời thường, trả lời ngắn, không liệt kê\n/hoc_thuat - khóa luận văn, có đủ 1,2,3,4,5,6,7,8 + Tài liệu tham khảo\n/mode - coi đang ở chế độ nào\n/reset - xóa trí nhớ + xóa chế độ đã khóa, về tự động")

@bot.message_handler(commands=['don_gian', 'thuong', 'simple'])
def set_simple(message):
    user_modes[message.chat.id] = "simple"
    histories[message.chat.id] = []
    bot.reply_to(message, "Đã khóa chế độ ĐỜI THƯỜNG. Hỏi gì cũng trả lời ngắn, tự nhiên, không liệt kê 1,2,3,4. Gõ /hoc_thuat để đổi, /reset để về tự động.")

@bot.message_handler(commands=['hoc_thuat', 'academic'])
def set_academic(message):
    user_modes[message.chat.id] = "academic"
    histories[message.chat.id] = []
    bot.reply_to(message, "Đã khóa chế độ HỌC THUẬT. Hỏi gì cũng làm khung luận văn đủ 1,2,3,4,5,6,7,8 + Tài liệu tham khảo ở cuối. Gõ /don_gian để đổi, /reset để về tự động.")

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

    system, format_note, mode_name = choose_system(chat_id, message.text or "")
    print(f"Chat {chat_id} mode: {mode_name}")

    history = histories.get(chat_id, [])
    history.append(f"Người dùng: {message.text or ''}")
    history = history[-6:]
    histories[chat_id] = history
    prompt = "\n".join(history)
    answer, err = ask_gemini(prompt, system, format_note)

    stop_typing.set()
    try:
        bot.delete_message(chat_id, thinking.message_id)
    except:
        pass

    if not answer:
        bot.reply_to(message, "Bot đang bận, đợi 1 phút gửi lại nhé.")
        return
    answer = clean_text(answer)
    history.append(f"Bot: {answer}")
    histories[chat_id] = history[-6:]
    for chunk in split_text(answer):
        bot.send_message(chat_id, chunk)

print("Bot đang chạy...")
bot.infinity_polling(skip_pending=True)
