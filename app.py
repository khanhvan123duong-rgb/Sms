import os
import time
import threading
import requests
from flask import Flask

app = Flask(__name__)

# ============================================================
# WEB SERVER
# ============================================================

@app.route('/')
def index():
    return 'Xin chào 👋', 200

@app.route('/healthz')
def healthz():
    return 'OK', 200

# ============================================================
# KEEP-ALIVE PINGERS (3 workers, mỗi cái ping mỗi 14 phút)
# ============================================================

def get_self_url():
    domains = os.environ.get('RENDER_EXTERNAL_URL', '')
    if domains:
        return domains.rstrip('/')
    return 'http://localhost:' + str(os.environ.get('PORT', '5000'))

def keep_alive_worker(offset_seconds):
    time.sleep(offset_seconds)
    while True:
        try:
            url = get_self_url() + '/healthz'
            requests.get(url, timeout=10)
        except Exception:
            pass
        time.sleep(14 * 60)  # ping mỗi 14 phút

def start_keep_alive():
    offsets = [0, 7 * 60, int(4.5 * 60)]  # 0s, 7 phút, 4.5 phút
    for i, offset in enumerate(offsets):
        t = threading.Thread(target=keep_alive_worker, args=(offset,), daemon=True)
        t.name = f'keep_alive_{i}'
        t.start()

if __name__ == '__main__':
    start_keep_alive()
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
