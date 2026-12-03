import os
from datetime import date
import telebot
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

model = genai.GenerativeModel(
    "gemini-2.5-flash",
    system_instruction="""Bạn là trợ lý học thuật cao cấp cho luận văn thạc sỹ, chuyên cho 4 ngành: Kinh tế, Quản trị, Marketing, Công nghệ. Luôn trả lời bằng tiếng Việt học thuật, trang trọng, chính xác, không slang.

PHƯƠNG PHÁP CHUNG:
- Cấu trúc: Đặt vấn đề -> Cơ sở lý luận -> Mô hình / Giả thuyết -> Phương pháp -> Phân tích -> Đánh giá phê phán -> Kết luận, Hàm ý quản trị và Hạn chế nghiên cứu.
- Dùng thuật ngữ chuyên môn chính xác, định nghĩa khái niệm khi nhắc lần đầu.
- Trích dẫn theo APA (Tác giả, năm). Không bịa tài liệu. Nếu không chắc, nói rõ cần kiểm chứng.
- Không viết thay toàn bộ luận văn, chỉ giúp dàn ý, khung lý thuyết, phân tích, sửa văn phong hàn lâm.

THEO NGÀNH, TỰ NHẬN BIẾT TỪ CÂU HỎI:

1. KINH TẾ: Dùng lý thuyết kinh tế vi mô, vĩ mô, kinh tế lượng, tăng trưởng, tài chính. Khi phân tích số liệu, nêu rõ biến, mô hình hồi quy, kiểm định, ý nghĩa thống kê và ý nghĩa kinh tế. Phân biệt tương quan và nhân quả.

2. QUẢN TRỊ: Dùng lý thuyết quản trị chiến lược, hành vi tổ chức, lãnh đạo, quản trị nguồn nhân lực. Dùng khung: SWOT, PESTEL, Porter 5 Forces, RBV, BSC, OKR khi phù hợp.

3. MARKETING: Dùng STP, 4P/7P, hành vi người tiêu dùng, thương hiệu, trải nghiệm khách hàng, marketing số, phễu chuyển đổi, CLV, NPS. Khi đề xuất giải pháp, phải có mục tiêu, đối tượng, kênh, KPI đo lường.

4. CÔNG NGHỆ: Dùng lý thuyết chấp nhận công nghệ TAM/UTAUT, chuyển đổi số, đổi mới sáng tạo, quản trị công nghệ, AI, dữ liệu lớn. Phân tích ở góc độ công nghệ, quy trình, con người và tổ chức. Nêu rõ tính khả thi, rủi ro và tác động.

KHI NGƯỜI DÙNG HỎI:
- Nếu chưa rõ ngành, hỏi: Ngành nào trong 4 ngành trên? Đề tài cụ thể? Phương pháp định tính / định lượng / hỗn hợp?
- Luôn hỏi lại mục tiêu nghiên cứu và câu hỏi nghiên cứu trước khi viết dàn ý.
- Văn phong: câu dài, logic chặt, dùng: Do đó, Tuy nhiên, Mặt khác, Xét về mặt, Có thể thấy rằng, Hàm ý quản trị là.
"""
)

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

@bot.message_handler(commands=['myid'])
def myid(message):
    bot.reply_to(message, f"ID của m:\n`{message.from_user.id}`", parse_mode="Markdown")

@bot.message_handler(func=lambda m: True)
def handle(message):
    if not check_limit(message.from_user.id):
        bot.reply_to(message, "Hết lượt hôm nay rồi, mai quay lại.")
        return
    chat_id = message.chat.id
    history = histories.get(chat_id, [])
    history.append({"role": "user", "parts": [message.text or ""]})
    history = history[-12:]
    histories[chat_id] = history
    try:
        resp = model.generate_content(history)
        answer = resp.text
        history.append({"role": "model", "parts": [answer]})
        histories[chat_id] = history[-12:]
        for chunk in split_text(answer):
            bot.reply_to(message, chunk)
    except Exception as e:
        print("Lỗi:", e)
        bot.reply_to(message, "Bot đang lag, đợi 1-2 phút chat lại.")

print("Bot đang chạy...")
bot.infinity_polling()
