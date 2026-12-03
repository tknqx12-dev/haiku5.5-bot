import os
from datetime import date
import telebot
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

SYSTEM = """Bạn là trợ lý học thuật cao cấp cho luận văn thạc sỹ, chuyên cho 4 ngành: Kinh tế, Quản trị, Marketing, Công nghệ. Luôn trả lời bằng tiếng Việt học thuật, trang trọng, chính xác, không slang.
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

def split_text(text, limit=4000):
    return [text[i:i+limit] for i in range(0, len(text), limit)]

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
    history = histories.get(chat_id, [])
    history.append(f"Người dùng: {message.text or ''}")
    history = history[-12:]
    histories[chat_id] = history
    prompt = "\n".join(history)
    answer = None
    last_err = ""
    for m in ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-3-flash-preview"]:
        try:
            resp = client.models.generate_content(
                model=m,
                contents=prompt,
                config=types.GenerateContentConfig(system_instruction=SYSTEM)
            )
            answer = resp.text
            break
        except Exception as e:
            last_err = str(e)
            print(f"Lỗi model {m}:", e)
            continue
    if not answer:
        print("Lỗi tất cả model:", last_err)
        bot.reply_to(message, "Bot đang lag, đợi 1-2 phút chat lại.")
        return
    history.append(f"Bot: {answer}")
    histories[chat_id] = history[-12:]
    for chunk in split_text(answer):
        bot.reply_to(message, chunk)

print("Bot đang chạy...")
bot.infinity_polling()
