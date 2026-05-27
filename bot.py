import os
import json
import time
import threading
import requests
import telebot
from telebot import types
from datetime import datetime, timezone, timedelta

# ============================================================
# CẤU HÌNH
# ============================================================
BOT_TOKEN = '8806786620:AAGaW1u50iN-2I0cZ1z79SPviZvxs_PQc2k'
ADMIN_ID = 8401914033
KEY_SERVER = 'https://vkhanhdev2026-kvuf.onrender.com'

VN_TZ = timezone(timedelta(hours=7))

bot = telebot.TeleBot(BOT_TOKEN, parse_mode='HTML')

# ============================================================
# LƯU TRỮ DỮ LIỆU NGƯỜI DÙNG
# ============================================================
DATA_DIR = '/data' if os.path.isdir('/data') else os.path.dirname(os.path.abspath(__file__))
USERS_FILE = os.path.join(DATA_DIR, 'users.json')

def load_data():
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {'users': {}, 'bot_stopped': False}

def save_data(data):
    try:
        with open(USERS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f'[LỖI] Không lưu được data: {e}')

data_lock = threading.Lock()
db = load_data()

def get_user(user_id):
    uid = str(user_id)
    with data_lock:
        return db['users'].get(uid)

def save_user(user_id, user_obj):
    uid = str(user_id)
    with data_lock:
        db['users'][uid] = user_obj
        save_data(db)

def is_bot_stopped():
    with data_lock:
        return db.get('bot_stopped', False)

def set_bot_stopped(val):
    with data_lock:
        db['bot_stopped'] = val
        save_data(db)

# ============================================================
# ANTI-SPAM
# ============================================================
user_msg_times = {}
spam_lock = threading.Lock()

def check_spam(user_id):
    now = time.time()
    uid = str(user_id)
    with spam_lock:
        times = user_msg_times.get(uid, [])
        times = [t for t in times if now - t < 5]
        times.append(now)
        user_msg_times[uid] = times
        if len(times) > 5:
            return True
    return False

# ============================================================
# HELPER: MÚI GIỜ VN
# ============================================================
def now_vn():
    return datetime.now(VN_TZ).strftime('%H:%M:%S %d/%m/%Y')

def format_time_remaining(expire_ts):
    if not expire_ts:
        return 'không giới hạn'
    remaining = expire_ts - time.time()
    if remaining <= 0:
        return 'đã hết hạn'
    h = int(remaining // 3600)
    m = int((remaining % 3600) // 60)
    s = int(remaining % 60)
    if h > 0:
        return f'{h} giờ {m} phút'
    elif m > 0:
        return f'{m} phút {s} giây'
    return f'{s} giây'

def detect_carrier(phone):
    phone = phone.replace('+84', '0')
    if not phone.startswith('0'):
        return 'Không xác định'
    prefix3 = phone[:3]
    prefix4 = phone[:4]
    viettel = ['032','033','034','035','036','037','038','039','086','096','097','098','086']
    mobifone = ['070','079','077','076','078','089','090','093']
    vinaphone = ['081','082','083','084','085','088','091','094']
    vietnamobile = ['052','056','058','092']
    gmobile = ['059','099']
    reddi = ['055','056']
    if prefix3 in viettel or prefix4[1:4] in [v[1:] for v in viettel]:
        return 'Viettel'
    if prefix3 in mobifone:
        return 'Mobifone'
    if prefix3 in vinaphone:
        return 'Vinaphone'
    if prefix3 in vietnamobile:
        return 'Vietnamobile'
    if prefix3 in gmobile:
        return 'Gmobile'
    return 'Không xác định'

def normalize_phone(phone):
    phone = phone.strip()
    if phone.startswith('+84'):
        phone = '0' + phone[3:]
    elif phone.startswith('84') and len(phone) == 11:
        phone = '0' + phone[2:]
    return phone

# ============================================================
# KEY SYSTEM
# ============================================================
def verify_key(key, user_id):
    try:
        r = requests.post(f'{KEY_SERVER}/api/verify', json={
            'key': key, 'user_id': str(user_id)
        }, timeout=10)
        data = r.json()
        return data
    except Exception as e:
        return {'success': False, 'message': str(e)}

def get_key_link(user_id):
    try:
        r = requests.get(f'{KEY_SERVER}/api/getkey', params={'user_id': str(user_id)}, timeout=10)
        data = r.json()
        return data.get('link', KEY_SERVER)
    except Exception:
        return KEY_SERVER

# ============================================================
# KEYBOARDS / MENUS
# ============================================================
def main_menu_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton('📱 Spam SMS', callback_data='menu_sms'),
        types.InlineKeyboardButton('🔑 Kích hoạt Key', callback_data='menu_key'),
    )
    kb.add(
        types.InlineKeyboardButton('📋 Thông tin Key', callback_data='menu_keyinfo'),
        types.InlineKeyboardButton('🆘 Lấy Key miễn phí', callback_data='menu_getkey'),
    )
    kb.add(
        types.InlineKeyboardButton('ℹ️ Hướng dẫn', callback_data='menu_help'),
    )
    return kb

def admin_menu_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton('📋 Danh sách người dùng', callback_data='adm_ds'),
        types.InlineKeyboardButton('📢 Thông báo tất cả', callback_data='adm_tb'),
    )
    kb.add(
        types.InlineKeyboardButton('🔴 Dừng bot', callback_data='adm_stopbot'),
        types.InlineKeyboardButton('🟢 Bật bot', callback_data='adm_startbot'),
    )
    kb.add(
        types.InlineKeyboardButton('🔓 Unban người dùng', callback_data='adm_unban'),
    )
    return kb

# ============================================================
# AUTO-DELETE MESSAGE HELPER
# ============================================================
def auto_delete(chat_id, msg_id, delay=30):
    def _del():
        time.sleep(delay)
        try:
            bot.delete_message(chat_id, msg_id)
        except Exception:
            pass
    threading.Thread(target=_del, daemon=True).start()

# ============================================================
# XỬ LÝ TRẠNG THÁI NGƯỜI DÙNG (conversation state)
# ============================================================
user_states = {}
state_lock = threading.Lock()

def set_state(user_id, state, data=None):
    with state_lock:
        user_states[str(user_id)] = {'state': state, 'data': data or {}}

def get_state(user_id):
    with state_lock:
        return user_states.get(str(user_id), {'state': None, 'data': {}})

def clear_state(user_id):
    with state_lock:
        user_states.pop(str(user_id), None)

# ============================================================
# /start
# ============================================================
@bot.message_handler(commands=['start'])
def cmd_start(msg):
    if check_spam(msg.from_user.id):
        return
    uid = msg.from_user.id
    username = msg.from_user.username or ''
    fname = msg.from_user.first_name or ''
    lname = msg.from_user.last_name or ''
    name = f'{fname} {lname}'.strip()

    user = get_user(uid)
    is_new = user is None
    if is_new:
        user = {
            'id': uid,
            'username': f'@{username}' if username else 'Không có',
            'name': name,
            'joined_at': now_vn(),
            'key': None,
            'key_expire': None,
            'banned': False,
            'ban_reason': '',
        }
        save_user(uid, user)
        # Thông báo admin
        try:
            notif = (
                f'🆕 <b>NGƯỜI DÙNG MỚI</b>\n'
                f'━━━━━━━━━━━━━━━━\n'
                f'👤 Tên: <b>{name}</b>\n'
                f'🪪 Username: {user["username"]}\n'
                f'🆔 ID: <code>{uid}</code>\n'
                f'🕐 Thời gian: {now_vn()}\n'
                f'━━━━━━━━━━━━━━━━'
            )
            bot.send_message(ADMIN_ID, notif)
        except Exception:
            pass

    if user.get('banned'):
        bot.send_message(msg.chat.id, f'❌ Tài khoản của bạn đã bị ban.\nLý do: {user.get("ban_reason", "Không rõ")}')
        return

    if is_bot_stopped() and uid != ADMIN_ID:
        bot.send_message(msg.chat.id, '🔴 Bot đang tạm dừng. Vui lòng quay lại sau.')
        return

    greet = (
        f'👋 Xin chào, <b>{name}</b>!\n\n'
        f'🤖 Đây là bot Spam SMS tổng hợp\n'
        f'✅ Bot đang hoạt động bình thường\n\n'
        f'👇 Nhấn /menu để xem các chức năng'
    )
    bot.send_message(msg.chat.id, greet)

# ============================================================
# /menu
# ============================================================
@bot.message_handler(commands=['menu'])
def cmd_menu(msg):
    if check_spam(msg.from_user.id):
        return
    uid = msg.from_user.id
    if is_bot_stopped() and uid != ADMIN_ID:
        bot.send_message(msg.chat.id, '🔴 Bot đang tạm dừng.')
        return
    user = get_user(uid)
    if user and user.get('banned'):
        bot.send_message(msg.chat.id, '❌ Tài khoản bị ban.')
        return
    _show_menu(msg.chat.id, uid)

def _show_menu(chat_id, uid):
    user = get_user(uid)
    key_status = '❌ Chưa có key'
    if user and user.get('key'):
        exp = user.get('key_expire')
        if exp and time.time() > exp:
            key_status = '⚠️ Key đã hết hạn'
        elif exp:
            key_status = f'✅ Key còn: {format_time_remaining(exp)}'
        else:
            key_status = '✅ Key vĩnh viễn'
    text = (
        f'📋 <b>MENU CHÍNH</b>\n'
        f'━━━━━━━━━━━━━━━━\n'
        f'🔑 Trạng thái key: {key_status}\n'
        f'━━━━━━━━━━━━━━━━\n'
        f'Chọn chức năng bên dưới 👇'
    )
    bot.send_message(chat_id, text, reply_markup=main_menu_kb())

# ============================================================
# /taokey — lấy link key miễn phí
# ============================================================
@bot.message_handler(commands=['taokey'])
def cmd_taokey(msg):
    if check_spam(msg.from_user.id):
        return
    uid = msg.from_user.id
    m = bot.send_message(msg.chat.id, '⏳ Đang tạo link lấy key...')
    link = get_key_link(uid)
    edit_text = (
        f'🔑 <b>LẤY KEY MIỄN PHÍ</b>\n'
        f'━━━━━━━━━━━━━━━━\n'
        f'📎 Link: {link}\n\n'
        f'📖 Hướng dẫn:\n'
        f'1. Bấm vào link trên\n'
        f'2. Làm theo hướng dẫn để lấy key\n'
        f'3. Dùng /key [KEY] để kích hoạt\n'
        f'━━━━━━━━━━━━━━━━'
    )
    bot.edit_message_text(edit_text, msg.chat.id, m.message_id)

# ============================================================
# /key — kích hoạt key
# ============================================================
@bot.message_handler(commands=['key'])
def cmd_key(msg):
    if check_spam(msg.from_user.id):
        return
    uid = msg.from_user.id
    parts = msg.text.strip().split(maxsplit=1)
    if len(parts) < 2:
        set_state(uid, 'waiting_key')
        rm = bot.send_message(msg.chat.id, '🔑 Nhập key của bạn:')
        auto_delete(msg.chat.id, rm.message_id, 60)
        return
    _activate_key(msg.chat.id, uid, parts[1].strip())

def _activate_key(chat_id, uid, key):
    m = bot.send_message(chat_id, '⏳ Đang xác minh key...')
    result = verify_key(key, uid)
    if result.get('success'):
        expire = result.get('expire_at')
        user = get_user(uid) or {'id': uid, 'name': '', 'username': '', 'joined_at': now_vn(), 'banned': False, 'ban_reason': ''}
        user['key'] = key
        user['key_expire'] = expire
        save_user(uid, user)
        exp_str = format_time_remaining(expire) if expire else 'Vĩnh viễn'
        text = (
            f'✅ <b>Kích hoạt key thành công!</b>\n'
            f'━━━━━━━━━━━━━━━━\n'
            f'🔑 Key: <code>{key}</code>\n'
            f'⏳ Hạn dùng: {exp_str}\n'
            f'━━━━━━━━━━━━━━━━\n'
            f'Dùng /menu để bắt đầu spam SMS!'
        )
    else:
        text = (
            f'❌ <b>Key không hợp lệ!</b>\n'
            f'Lý do: {result.get("message", "Sai key hoặc đã hết hạn")}\n\n'
            f'Dùng /taokey để lấy key miễn phí'
        )
    bot.edit_message_text(text, chat_id, m.message_id)

# ============================================================
# /sms — spam SMS
# ============================================================
@bot.message_handler(commands=['sms'])
def cmd_sms(msg):
    if check_spam(msg.from_user.id):
        return
    uid = msg.from_user.id
    if is_bot_stopped() and uid != ADMIN_ID:
        bot.send_message(msg.chat.id, '🔴 Bot đang tạm dừng.')
        return
    user = get_user(uid)
    if not user:
        bot.send_message(msg.chat.id, '❌ Bạn chưa /start. Gõ /start trước.')
        return
    if user.get('banned'):
        bot.send_message(msg.chat.id, '❌ Tài khoản bị ban.')
        return
    # Kiểm tra key
    if uid != ADMIN_ID:
        if not user.get('key'):
            bot.send_message(msg.chat.id, '❌ Bạn chưa có key. Dùng /taokey để lấy key miễn phí.')
            return
        expire = user.get('key_expire')
        if expire and time.time() > expire:
            bot.send_message(msg.chat.id, '❌ Key đã hết hạn. Dùng /taokey để lấy key mới.')
            return

    parts = msg.text.strip().split()
    if len(parts) < 3:
        set_state(uid, 'waiting_sms_phone')
        rm = bot.send_message(msg.chat.id, '📱 Nhập số điện thoại cần spam:')
        auto_delete(msg.chat.id, rm.message_id, 60)
        return

    phone = normalize_phone(parts[1])
    try:
        count = min(int(parts[2]), 99)
    except ValueError:
        bot.send_message(msg.chat.id, '❌ Số lần không hợp lệ (phải là số nguyên)')
        return

    _start_sms(msg.chat.id, uid, phone, count)

def _start_sms(chat_id, uid, phone, count):
    carrier = detect_carrier(phone)
    m = bot.send_message(
        chat_id,
        f'🚀 <b>BẮT ĐẦU SPAM SMS</b>\n'
        f'━━━━━━━━━━━━━━━━\n'
        f'📱 SĐT: <code>{phone}</code>\n'
        f'📡 Mạng: {carrier}\n'
        f'🔁 Số lần: {count}\n'
        f'⏳ Đang xử lý...\n'
        f'━━━━━━━━━━━━━━━━\n'
        f'<i>Vui lòng chờ, không spam lệnh!</i>'
    )

    def run_task():
        try:
            import tool
            start_time = time.time()

            def progress_cb(i, total):
                try:
                    bot.edit_message_text(
                        f'🚀 <b>ĐANG SPAM SMS</b>\n'
                        f'━━━━━━━━━━━━━━━━\n'
                        f'📱 SĐT: <code>{phone}</code>\n'
                        f'📡 Mạng: {carrier}\n'
                        f'✅ Đã chạy: {i}/{total} lần\n'
                        f'⏳ Đang xử lý...\n'
                        f'━━━━━━━━━━━━━━━━',
                        chat_id, m.message_id
                    )
                except Exception:
                    pass

            tool.run_for_bot(phone, count, progress_cb)
            elapsed = int(time.time() - start_time)
            bot.edit_message_text(
                f'✅ <b>SPAM HOÀN TẤT!</b>\n'
                f'━━━━━━━━━━━━━━━━\n'
                f'📱 SĐT: <code>{phone}</code>\n'
                f'📡 Mạng: {carrier}\n'
                f'✅ Đã spam: {count} lần\n'
                f'⏱ Thời gian: {elapsed}s\n'
                f'━━━━━━━━━━━━━━━━\n'
                f'🕐 {now_vn()}',
                chat_id, m.message_id
            )
        except Exception as e:
            try:
                bot.edit_message_text(f'❌ Lỗi khi spam: {str(e)[:200]}', chat_id, m.message_id)
            except Exception:
                pass

    threading.Thread(target=run_task, daemon=True).start()

# ============================================================
# ADMIN COMMANDS
# ============================================================
@bot.message_handler(commands=['admin'])
def cmd_admin(msg):
    if msg.from_user.id != ADMIN_ID:
        return
    bot.send_message(msg.chat.id, '🛡 <b>ADMIN PANEL</b>', reply_markup=admin_menu_kb())

@bot.message_handler(commands=['ds'])
def cmd_ds(msg):
    if msg.from_user.id != ADMIN_ID:
        return
    with data_lock:
        users = db.get('users', {})
    if not users:
        bot.send_message(msg.chat.id, 'Chưa có người dùng nào.')
        return
    lines = [f'📋 <b>DANH SÁCH NGƯỜI DÙNG ({len(users)})</b>\n━━━━━━━━━━━━━━━━']
    for i, (uid, u) in enumerate(list(users.items())[:50], 1):
        status = '🚫' if u.get('banned') else '✅'
        key_ok = '🔑' if u.get('key') else '❌'
        lines.append(f'{i}. {status}{key_ok} <code>{uid}</code> | {u.get("name","?")} | {u.get("username","?")}')
    if len(users) > 50:
        lines.append(f'... và {len(users)-50} người dùng khác')
    # Gửi từng phần nếu quá dài
    text = '\n'.join(lines)
    if len(text) > 4000:
        chunks = [lines[i:i+20] for i in range(0, len(lines), 20)]
        for chunk in chunks:
            bot.send_message(msg.chat.id, '\n'.join(chunk))
    else:
        bot.send_message(msg.chat.id, text)

@bot.message_handler(commands=['tb'])
def cmd_tb(msg):
    if msg.from_user.id != ADMIN_ID:
        return
    parts = msg.text.strip().split(maxsplit=1)
    if len(parts) < 2:
        set_state(ADMIN_ID, 'waiting_broadcast')
        bot.send_message(msg.chat.id, '📢 Nhập nội dung thông báo gửi cho tất cả người dùng:')
        return
    _broadcast(msg.chat.id, parts[1])

def _broadcast(chat_id, text):
    with data_lock:
        users = list(db.get('users', {}).keys())
    success = 0
    fail = 0
    m = bot.send_message(chat_id, f'📢 Đang gửi cho {len(users)} người dùng...')
    for uid in users:
        try:
            bot.send_message(int(uid), f'📢 <b>THÔNG BÁO TỪ ADMIN</b>\n━━━━━━━━━━━━━━━━\n{text}')
            success += 1
        except Exception:
            fail += 1
        time.sleep(0.05)
    bot.edit_message_text(f'✅ Đã gửi: {success} | ❌ Thất bại: {fail}', chat_id, m.message_id)

@bot.message_handler(commands=['stopbot'])
def cmd_stopbot(msg):
    if msg.from_user.id != ADMIN_ID:
        return
    set_bot_stopped(True)
    bot.send_message(msg.chat.id, '🔴 Bot đã tạm dừng. Dùng /startbot để bật lại.')

@bot.message_handler(commands=['startbot'])
def cmd_startbot(msg):
    if msg.from_user.id != ADMIN_ID:
        return
    set_bot_stopped(False)
    bot.send_message(msg.chat.id, '🟢 Bot đã được bật trở lại.')

@bot.message_handler(commands=['unban'])
def cmd_unban(msg):
    if msg.from_user.id != ADMIN_ID:
        return
    parts = msg.text.strip().split()
    if len(parts) < 2:
        set_state(ADMIN_ID, 'waiting_unban')
        bot.send_message(msg.chat.id, '🔓 Nhập ID người dùng cần unban:')
        return
    uid = parts[1].strip()
    _do_unban(msg.chat.id, uid)

@bot.message_handler(commands=['ban'])
def cmd_ban(msg):
    if msg.from_user.id != ADMIN_ID:
        return
    parts = msg.text.strip().split(maxsplit=2)
    if len(parts) < 2:
        bot.send_message(msg.chat.id, '❌ Cú pháp: /ban [ID] [lý do]')
        return
    uid = parts[1].strip()
    reason = parts[2].strip() if len(parts) > 2 else 'Không có lý do'
    _do_ban(msg.chat.id, uid, reason)

def _do_ban(chat_id, uid, reason):
    user = get_user(int(uid) if uid.isdigit() else uid)
    if not user:
        bot.send_message(chat_id, f'❌ Không tìm thấy user ID: {uid}')
        return
    user['banned'] = True
    user['ban_reason'] = reason
    save_user(user['id'], user)
    bot.send_message(chat_id, f'✅ Đã ban user <code>{uid}</code>\nLý do: {reason}')
    try:
        bot.send_message(int(uid), f'🚫 Tài khoản của bạn đã bị ban.\nLý do: {reason}')
    except Exception:
        pass

def _do_unban(chat_id, uid):
    user = get_user(int(uid) if uid.isdigit() else uid)
    if not user:
        bot.send_message(chat_id, f'❌ Không tìm thấy user ID: {uid}')
        return
    user['banned'] = False
    user['ban_reason'] = ''
    save_user(user['id'], user)
    bot.send_message(chat_id, f'✅ Đã unban user <code>{uid}</code>')
    try:
        bot.send_message(int(uid), '✅ Tài khoản của bạn đã được gỡ ban. Gõ /start để tiếp tục.')
    except Exception:
        pass

# ============================================================
# XỬ LÝ CALLBACK BUTTONS
# ============================================================
@bot.callback_query_handler(func=lambda c: True)
def handle_callback(call):
    uid = call.from_user.id
    cid = call.message.chat.id
    mid = call.message.message_id
    data = call.data

    if data == 'menu_sms':
        if is_bot_stopped() and uid != ADMIN_ID:
            bot.answer_callback_query(call.id, '🔴 Bot đang tạm dừng!', show_alert=True)
            return
        user = get_user(uid)
        if uid != ADMIN_ID:
            if not user or not user.get('key'):
                bot.answer_callback_query(call.id, '❌ Bạn chưa có key!', show_alert=True)
                bot.send_message(cid, '❌ Bạn chưa có key.\nDùng /taokey để lấy key miễn phí.')
                return
            expire = user.get('key_expire')
            if expire and time.time() > expire:
                bot.answer_callback_query(call.id, '❌ Key đã hết hạn!', show_alert=True)
                return
        bot.answer_callback_query(call.id)
        set_state(uid, 'waiting_sms_phone')
        rm = bot.send_message(cid, '📱 Nhập số điện thoại cần spam:')
        auto_delete(cid, rm.message_id, 60)

    elif data == 'menu_key':
        bot.answer_callback_query(call.id)
        set_state(uid, 'waiting_key')
        rm = bot.send_message(cid, '🔑 Nhập key của bạn:')
        auto_delete(cid, rm.message_id, 60)

    elif data == 'menu_keyinfo':
        bot.answer_callback_query(call.id)
        user = get_user(uid)
        if not user or not user.get('key'):
            bot.send_message(cid, '❌ Bạn chưa có key. Dùng /taokey để lấy.')
            return
        expire = user.get('key_expire')
        if expire and time.time() > expire:
            status = '⚠️ Đã hết hạn'
        elif expire:
            status = f'✅ Còn lại: {format_time_remaining(expire)}'
        else:
            status = '✅ Vĩnh viễn'
        bot.send_message(cid,
            f'🔑 <b>THÔNG TIN KEY</b>\n'
            f'━━━━━━━━━━━━━━━━\n'
            f'🔑 Key: <code>{user["key"]}</code>\n'
            f'⏳ Trạng thái: {status}\n'
            f'━━━━━━━━━━━━━━━━'
        )

    elif data == 'menu_getkey':
        bot.answer_callback_query(call.id)
        m = bot.send_message(cid, '⏳ Đang tạo link...')
        link = get_key_link(uid)
        bot.edit_message_text(
            f'🔑 <b>LẤY KEY MIỄN PHÍ</b>\n'
            f'━━━━━━━━━━━━━━━━\n'
            f'📎 {link}\n\n'
            f'Làm theo hướng dẫn trên trang rồi dùng /key [KEY] để kích hoạt.',
            cid, m.message_id
        )

    elif data == 'menu_help':
        bot.answer_callback_query(call.id)
        bot.send_message(cid,
            f'📖 <b>HƯỚNG DẪN SỬ DỤNG</b>\n'
            f'━━━━━━━━━━━━━━━━\n'
            f'1. /start — Bắt đầu\n'
            f'2. /taokey — Lấy link key miễn phí\n'
            f'3. /key [KEY] — Kích hoạt key\n'
            f'4. /sms [SĐT] [SỐ LẦN] — Spam SMS\n'
            f'5. /menu — Xem menu\n'
            f'━━━━━━━━━━━━━━━━\n'
            f'💡 Ví dụ: /sms 0912345678 5\n'
            f'(spam 5 lần vào số 0912345678)'
        )

    elif data == 'adm_ds':
        if uid != ADMIN_ID:
            bot.answer_callback_query(call.id, '❌ Không có quyền!', show_alert=True)
            return
        bot.answer_callback_query(call.id)
        cmd_ds(call.message)

    elif data == 'adm_tb':
        if uid != ADMIN_ID:
            bot.answer_callback_query(call.id, '❌ Không có quyền!', show_alert=True)
            return
        bot.answer_callback_query(call.id)
        set_state(ADMIN_ID, 'waiting_broadcast')
        bot.send_message(cid, '📢 Nhập nội dung thông báo:')

    elif data == 'adm_stopbot':
        if uid != ADMIN_ID:
            bot.answer_callback_query(call.id, '❌ Không có quyền!', show_alert=True)
            return
        set_bot_stopped(True)
        bot.answer_callback_query(call.id, '🔴 Đã dừng bot!', show_alert=True)

    elif data == 'adm_startbot':
        if uid != ADMIN_ID:
            bot.answer_callback_query(call.id, '❌ Không có quyền!', show_alert=True)
            return
        set_bot_stopped(False)
        bot.answer_callback_query(call.id, '🟢 Bot đã bật!', show_alert=True)

    elif data == 'adm_unban':
        if uid != ADMIN_ID:
            bot.answer_callback_query(call.id, '❌ Không có quyền!', show_alert=True)
            return
        bot.answer_callback_query(call.id)
        set_state(ADMIN_ID, 'waiting_unban')
        bot.send_message(cid, '🔓 Nhập ID người dùng cần unban:')

# ============================================================
# XỬ LÝ TIN NHẮN THÔNG THƯỜNG (conversation flow)
# ============================================================
@bot.message_handler(func=lambda m: True)
def handle_text(msg):
    if check_spam(msg.from_user.id):
        return
    uid = msg.from_user.id
    text = msg.text.strip() if msg.text else ''

    if is_bot_stopped() and uid != ADMIN_ID:
        return

    user = get_user(uid)
    if user and user.get('banned'):
        return

    st = get_state(uid)
    state = st.get('state')

    # --- Waiting for key ---
    if state == 'waiting_key':
        clear_state(uid)
        auto_delete(msg.chat.id, msg.message_id, 5)
        _activate_key(msg.chat.id, uid, text)
        return

    # --- Waiting for SMS phone ---
    if state == 'waiting_sms_phone':
        phone = normalize_phone(text)
        if not phone.startswith('0') or len(phone) < 10:
            rm = bot.send_message(msg.chat.id, '❌ Số điện thoại không hợp lệ. Nhập lại:')
            auto_delete(msg.chat.id, rm.message_id, 30)
            return
        set_state(uid, 'waiting_sms_count', {'phone': phone})
        auto_delete(msg.chat.id, msg.message_id, 5)
        rm = bot.send_message(msg.chat.id, f'✅ SĐT: <code>{phone}</code>\n\n🔢 Nhập số lần spam (1-99):')
        auto_delete(msg.chat.id, rm.message_id, 60)
        return

    # --- Waiting for SMS count ---
    if state == 'waiting_sms_count':
        phone = st['data'].get('phone', '')
        try:
            count = min(int(text), 99)
            if count < 1:
                raise ValueError
        except ValueError:
            rm = bot.send_message(msg.chat.id, '❌ Vui lòng nhập số từ 1 đến 99:')
            auto_delete(msg.chat.id, rm.message_id, 30)
            return
        clear_state(uid)
        auto_delete(msg.chat.id, msg.message_id, 5)
        _start_sms(msg.chat.id, uid, phone, count)
        return

    # --- Admin: waiting broadcast ---
    if state == 'waiting_broadcast' and uid == ADMIN_ID:
        clear_state(uid)
        _broadcast(msg.chat.id, text)
        return

    # --- Admin: waiting unban ---
    if state == 'waiting_unban' and uid == ADMIN_ID:
        clear_state(uid)
        _do_unban(msg.chat.id, text.strip())
        return

    # --- Default response ---
    if not text.startswith('/'):
        bot.send_message(msg.chat.id, '❓ Dùng /menu để xem các chức năng.')

# ============================================================
# KHỞI ĐỘNG BOT
# ============================================================
def start_bot():
    print('[BOT] Đang khởi động...')
    while True:
        try:
            bot.infinity_polling(timeout=60, long_polling_timeout=60)
        except Exception as e:
            print(f'[BOT] Lỗi polling: {e}. Tự restart sau 5s...')
            time.sleep(5)
