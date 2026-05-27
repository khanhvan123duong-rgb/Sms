import threading
import os

# Chạy Flask web server + Telegram bot song song
def run_flask():
    from app import app, start_keep_alive
    start_keep_alive()
    port = int(os.environ.get('PORT', 5000))
    print(f'[WEB] Flask đang chạy trên port {port}')
    app.run(host='0.0.0.0', port=port)

def run_bot():
    from bot import start_bot
    start_bot()

if __name__ == '__main__':
    print('[MAIN] Khởi động hệ thống...')

    # Chạy Flask trong thread riêng
    flask_thread = threading.Thread(target=run_flask, daemon=True, name='flask')
    flask_thread.start()

    # Chạy bot trong main thread (để bot có thể restart)
    run_bot()
