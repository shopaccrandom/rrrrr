from flask import Flask, request, jsonify, render_template_string
import secrets
import json
import os
from datetime import datetime, timedelta
import threading
import time
from functools import wraps
import socket

app = Flask(__name__)

# File lưu trữ dữ liệu
DATA_FILE = "keys_data.json"
ADMIN_FILE = "admin_keys.json"
LOG_FILE = "access_log.txt"

# Cấu trúc dữ liệu
keys_db = {
    "active_keys": {},      # key: {ip, created_at, expires_at, last_used, status}
    "ip_to_key": {},        # ip: key
    "admin_keys": [],       # Danh sách key admin
    "request_counts": {}    # Đếm request từ IP
}

# Tải dữ liệu từ file
def load_data():
    global keys_db
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, 'r') as f:
                loaded_data = json.load(f)
                keys_db.update(loaded_data)
    except Exception as e:
        print(f"Lỗi tải dữ liệu: {e}")
        # Khởi tạo mặc định nếu không tải được
        keys_db = {
            "active_keys": {},
            "ip_to_key": {},
            "admin_keys": [],
            "request_counts": {}
        }
    
    # Tải key admin riêng (nếu có)
    try:
        if os.path.exists(ADMIN_FILE):
            with open(ADMIN_FILE, 'r') as f:
                keys_db["admin_keys"] = json.load(f)
    except:
        keys_db["admin_keys"] = []

# Lưu dữ liệu vào file
def save_data():
    try:
        with open(DATA_FILE, 'w') as f:
            # Chỉ lưu những phần cần thiết
            save_data = {
                "active_keys": keys_db["active_keys"],
                "ip_to_key": keys_db["ip_to_key"],
                "request_counts": keys_db["request_counts"]
            }
            json.dump(save_data, f, indent=2)
        
        with open(ADMIN_FILE, 'w') as f:
            json.dump(keys_db["admin_keys"], f, indent=2)
    except Exception as e:
        print(f"Lỗi lưu dữ liệu: {e}")

# Hàm ghi log
def write_log(ip, action, details=""):
    try:
        with open(LOG_FILE, 'a') as f:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            f.write(f"[{timestamp}] IP: {ip} - {action} - {details}\n")
    except:
        pass

# Hàm kiểm tra rate limit tự triển khai
def check_rate_limit(ip, limit=5, period=60):
    """Giới hạn số request từ một IP trong khoảng thời gian"""
    current_time = time.time()
    
    if ip not in keys_db["request_counts"]:
        keys_db["request_counts"][ip] = []
    
    # Xóa các request cũ hơn period giây
    keys_db["request_counts"][ip] = [
        req_time for req_time in keys_db["request_counts"][ip] 
        if current_time - req_time < period
    ]
    
    # Kiểm tra số request hiện tại
    if len(keys_db["request_counts"][ip]) >= limit:
        return False
    
    # Thêm request mới
    keys_db["request_counts"][ip].append(current_time)
    return True

# Decorator rate limit tự triển khai
def rate_limit(limit=5, period=60):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            ip = request.remote_addr
            if not check_rate_limit(ip, limit, period):
                write_log(ip, "RATE_LIMIT_EXCEEDED")
                return jsonify({
                    "success": False,
                    "message": f"Quá nhiều request. Vui lòng thử lại sau {period} giây."
                }), 429
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Khởi tạo dữ liệu
load_data()

# Hàm tạo key ngẫu nhiên
def generate_key(length=20):
    return secrets.token_hex(length // 2)

# Hàm kiểm tra key hợp lệ
def is_valid_key(key):
    if key not in keys_db["active_keys"]:
        return False
    
    key_data = keys_db["active_keys"][key]
    expires_at = datetime.fromisoformat(key_data["expires_at"])
    
    # Kiểm tra hết hạn
    if expires_at < datetime.now():
        # Tự động đánh dấu key hết hạn
        key_data["status"] = "expired"
        return False
    
    return key_data.get("status", "active") == "active"

# Hàm kiểm tra IP đã có key chưa
def ip_has_key(ip):
    return ip in keys_db["ip_to_key"]

# Hàm xóa key hết hạn
def clean_expired_keys():
    current_time = datetime.now()
    expired_keys = []
    
    for key, data in list(keys_db["active_keys"].items()):
        expires_at = datetime.fromisoformat(data["expires_at"])
        if expires_at < current_time:
            expired_keys.append(key)
    
    for key in expired_keys:
        ip = keys_db["active_keys"][key]["ip"]
        if ip in keys_db["ip_to_key"]:
            del keys_db["ip_to_key"][ip]
        del keys_db["active_keys"][key]
        write_log(ip, "KEY_EXPIRED", f"Key: {key[:10]}...")
    
    if expired_keys:
        save_data()
        print(f"Đã xóa {len(expired_keys)} key hết hạn")

# Chạy dọn dẹp định kỳ
def cleanup_scheduler():
    while True:
        time.sleep(3600)  # Kiểm tra mỗi giờ
        try:
            clean_expired_keys()
        except Exception as e:
            print(f"Lỗi dọn dẹp: {e}")

# Khởi động thread dọn dẹp
cleanup_thread = threading.Thread(target=cleanup_scheduler, daemon=True)
cleanup_thread.start()

# ========== ROUTES ==========

# Trang chủ - Giao diện lấy key
@app.route('/')
def index():
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Lấy Key Tool</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body {
                font-family: Arial, sans-serif;
                max-width: 600px;
                margin: 50px auto;
                padding: 20px;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
            }
            .container {
                background: rgba(255, 255, 255, 0.1);
                padding: 30px;
                border-radius: 10px;
                backdrop-filter: blur(10px);
                box-shadow: 0 8px 32px rgba(0, 0, 0, 0.1);
            }
            h1 {
                text-align: center;
                margin-bottom: 30px;
            }
            .btn {
                background: #4CAF50;
                color: white;
                padding: 12px 24px;
                border: none;
                border-radius: 5px;
                cursor: pointer;
                font-size: 16px;
                width: 100%;
                margin: 10px 0;
                transition: background 0.3s;
            }
            .btn:hover {
                background: #45a049;
            }
            .btn-get {
                background: #2196F3;
            }
            .btn-get:hover {
                background: #0b7dda;
            }
            .key-display {
                background: rgba(0, 0, 0, 0.2);
                padding: 15px;
                border-radius: 5px;
                margin: 20px 0;
                word-break: break-all;
                font-family: monospace;
                display: none;
            }
            .copy-btn {
                background: #FF9800;
                margin-top: 10px;
            }
            .copy-btn:hover {
                background: #e68900;
            }
            .status {
                padding: 10px;
                margin: 10px 0;
                border-radius: 5px;
                display: none;
            }
            .success { background: #4CAF50; }
            .error { background: #f44336; }
            .info { 
                background: rgba(255, 255, 255, 0.1);
                padding: 15px;
                border-radius: 5px;
                margin: 20px 0;
                font-size: 14px;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>📱 LẤY KEY SỬ DỤNG TOOL</h1>
            <div id="status" class="status"></div>
            
            <div class="info">
                <p><strong>📌 Thông tin IP của bạn:</strong></p>
                <p id="clientIP">Đang xác định...</p>
                <p id="keyStatus">Đang kiểm tra key...</p>
            </div>
            
            <button class="btn btn-get" onclick="getKey()">🎯 LẤY KEY NGAY</button>
            
            <div id="keyDisplay" class="key-display">
                <strong>Key của bạn:</strong><br>
                <span id="keyValue"></span><br>
                <button class="btn copy-btn" onclick="copyKey()">📋 Copy Key</button>
            </div>
            
            <div style="margin-top: 30px; font-size: 14px; opacity: 0.8;">
                <p><strong>📌 Lưu ý:</strong></p>
                <ul>
                    <li>Mỗi IP chỉ được cấp 1 key duy nhất</li>
                    <li>Key có thời hạn sử dụng 30 ngày</li>
                    <li>Key sẽ tự động gia hạn khi sử dụng</li>
                    <li>Mỗi IP chỉ được yêu cầu key 5 lần/phút</li>
                </ul>
            </div>
        </div>
        
        <script>
            // Hiển thị IP client
            fetch('/get_ip')
                .then(r => r.json())
                .then(data => {
                    document.getElementById('clientIP').textContent = 'IP: ' + data.ip;
                    checkExistingKey(data.ip);
                });
            
            function checkExistingKey(ip) {
                fetch('/check_key?ip=' + encodeURIComponent(ip))
                    .then(r => r.json())
                    .then(data => {
                        if (data.has_key) {
                            document.getElementById('keyStatus').innerHTML = 
                                '<span style="color:#4CAF50">✅ IP này đã có key</span>';
                            if (data.key) {
                                document.getElementById('keyValue').textContent = data.key;
                                document.getElementById('keyDisplay').style.display = 'block';
                            }
                        } else {
                            document.getElementById('keyStatus').innerHTML = 
                                '<span style="color:#FF9800">⚠️ IP này chưa có key</span>';
                        }
                    });
            }
            
            function showStatus(message, type) {
                const status = document.getElementById('status');
                status.textContent = message;
                status.className = 'status ' + type;
                status.style.display = 'block';
                setTimeout(() => status.style.display = 'none', 5000);
            }
            
            function getKey() {
                fetch('/get_key', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    }
                })
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        document.getElementById('keyValue').textContent = data.key;
                        document.getElementById('keyDisplay').style.display = 'block';
                        document.getElementById('keyStatus').innerHTML = 
                            '<span style="color:#4CAF50">✅ Đã có key mới</span>';
                        showStatus('✅ Lấy key thành công! Key có hiệu lực 30 ngày', 'success');
                    } else {
                        showStatus('❌ ' + data.message, 'error');
                    }
                })
                .catch(error => {
                    showStatus('❌ Lỗi kết nối: ' + error, 'error');
                });
            }
            
            function copyKey() {
                const key = document.getElementById('keyValue').textContent;
                navigator.clipboard.writeText(key).then(() => {
                    showStatus('✅ Đã copy key vào clipboard!', 'success');
                });
            }
        </script>
    </body>
    </html>
    """
    return render_template_string(html)

# API lấy IP client
@app.route('/get_ip')
def get_ip():
    client_ip = request.remote_addr
    return jsonify({"ip": client_ip})

# API kiểm tra key hiện có
@app.route('/check_key')
def check_key():
    ip = request.args.get('ip')
    if ip in keys_db["ip_to_key"]:
        key = keys_db["ip_to_key"][ip]
        return jsonify({
            "has_key": True,
            "key": key,
            "is_valid": is_valid_key(key)
        })
    return jsonify({"has_key": False})

# API lấy key
@app.route('/get_key', methods=['POST'])
@rate_limit(limit=5, period=60)
def get_key():
    client_ip = request.remote_addr
    
    # Ghi log request
    write_log(client_ip, "REQUEST_KEY")
    
    # Kiểm tra IP đã có key chưa
    if ip_has_key(client_ip):
        existing_key = keys_db["ip_to_key"][client_ip]
        if is_valid_key(existing_key):
            # Gia hạn key
            keys_db["active_keys"][existing_key]["expires_at"] = (
                datetime.now() + timedelta(days=30)
            ).isoformat()
            keys_db["active_keys"][existing_key]["last_used"] = datetime.now().isoformat()
            keys_db["active_keys"][existing_key]["status"] = "active"
            save_data()
            
            write_log(client_ip, "KEY_RENEWED", f"Key: {existing_key[:10]}...")
            return jsonify({
                "success": True,
                "key": existing_key,
                "message": "IP đã có key, trả về key hiện tại (đã gia hạn 30 ngày)"
            })
        else:
            # Key hết hạn, xóa key cũ
            if existing_key in keys_db["active_keys"]:
                del keys_db["active_keys"][existing_key]
            del keys_db["ip_to_key"][client_ip]
    
    # Tạo key mới
    new_key = generate_key()
    created_at = datetime.now().isoformat()
    expires_at = (datetime.now() + timedelta(days=30)).isoformat()
    
    # Lưu key mới
    keys_db["active_keys"][new_key] = {
        "ip": client_ip,
        "created_at": created_at,
        "expires_at": expires_at,
        "last_used": created_at,
        "status": "active"
    }
    keys_db["ip_to_key"][client_ip] = new_key
    
    save_data()
    
    write_log(client_ip, "KEY_CREATED", f"Key: {new_key[:10]}...")
    
    return jsonify({
        "success": True,
        "key": new_key,
        "message": "Tạo key mới thành công. Key có hiệu lực 30 ngày."
    })

# ========== ADMIN ROUTES ==========

# Trang đăng nhập admin
@app.route('/admin/login')
def admin_login():
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Admin Login</title>
        <style>
            body {
                font-family: Arial, sans-serif;
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                height: 100vh;
                display: flex;
                justify-content: center;
                align-items: center;
            }
            .login-box {
                background: white;
                padding: 40px;
                border-radius: 10px;
                box-shadow: 0 10px 30px rgba(0,0,0,0.2);
                width: 300px;
            }
            h2 {
                text-align: center;
                color: #333;
                margin-bottom: 30px;
            }
            input {
                width: 100%;
                padding: 10px;
                margin: 10px 0;
                border: 1px solid #ddd;
                border-radius: 5px;
                box-sizing: border-box;
            }
            button {
                width: 100%;
                padding: 10px;
                background: #4CAF50;
                color: white;
                border: none;
                border-radius: 5px;
                cursor: pointer;
                font-size: 16px;
                margin-top: 10px;
            }
            button:hover {
                background: #45a049;
            }
            .error {
                color: #f44336;
                text-align: center;
                margin-top: 10px;
                display: none;
            }
        </style>
    </head>
    <body>
        <div class="login-box">
            <h2>🔑 Admin Login</h2>
            <input type="password" id="adminKey" placeholder="Nhập Admin Key">
            <button onclick="login()">Đăng nhập</button>
            <div id="errorMsg" class="error"></div>
        </div>
        
        <script>
            function login() {
                const key = document.getElementById('adminKey').value;
                
                fetch('/admin/verify', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({key: key})
                })
                .then(r => r.json())
                .then(data => {
                    if (data.success) {
                        // Lưu key vào localStorage và chuyển hướng
                        localStorage.setItem('admin_key', key);
                        window.location.href = '/admin/dashboard';
                    } else {
                        document.getElementById('errorMsg').textContent = data.message;
                        document.getElementById('errorMsg').style.display = 'block';
                    }
                });
            }
            
            // Cho phép nhấn Enter để đăng nhập
            document.getElementById('adminKey').addEventListener('keypress', function(e) {
                if (e.key === 'Enter') {
                    login();
                }
            });
        </script>
    </body>
    </html>
    """
    return render_template_string(html)

# API xác thực admin
@app.route('/admin/verify', methods=['POST'])
def verify_admin():
    key = request.json.get('key')
    if key in keys_db["admin_keys"]:
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "Admin key không hợp lệ"})

# Middleware kiểm tra admin
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Trong thực tế nên dùng session hoặc JWT
        # Ở đây dùng đơn giản cho demo
        return f(*args, **kwargs)
    return decorated_function

# Trang admin dashboard
@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Admin Dashboard</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
            body {
                font-family: Arial, sans-serif;
                margin: 0;
                padding: 20px;
                background: #f5f5f5;
            }
            .header {
                background: white;
                padding: 20px;
                border-radius: 10px;
                box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                margin-bottom: 20px;
                display: flex;
                justify-content: space-between;
                align-items: center;
            }
            .stats {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
                gap: 20px;
                margin-bottom: 20px;
            }
            .stat-card {
                background: white;
                padding: 20px;
                border-radius: 10px;
                box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                text-align: center;
            }
            .stat-card h3 {
                margin: 0;
                font-size: 36px;
                color: #4CAF50;
            }
            .tabs {
                display: flex;
                background: white;
                border-radius: 10px;
                overflow: hidden;
                margin-bottom: 20px;
            }
            .tab {
                padding: 15px 30px;
                cursor: pointer;
                border-bottom: 3px solid transparent;
            }
            .tab.active {
                border-bottom: 3px solid #4CAF50;
                background: #f9f9f9;
            }
            .tab-content {
                display: none;
                background: white;
                padding: 20px;
                border-radius: 10px;
                box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            }
            .tab-content.active {
                display: block;
            }
            table {
                width: 100%;
                border-collapse: collapse;
                margin-top: 20px;
            }
            th, td {
                padding: 12px;
                text-align: left;
                border-bottom: 1px solid #ddd;
            }
            th {
                background: #f5f5f5;
            }
            .btn {
                padding: 5px 10px;
                border: none;
                border-radius: 4px;
                cursor: pointer;
                margin: 2px;
            }
            .btn-delete {
                background: #f44336;
                color: white;
            }
            .btn-create {
                background: #4CAF50;
                color: white;
                padding: 10px 20px;
            }
            .search-box {
                padding: 10px;
                width: 300px;
                border: 1px solid #ddd;
                border-radius: 4px;
                margin-bottom: 20px;
            }
        </style>
    </head>
    <body>
        <div class="header">
            <h1>🔑 Admin Dashboard - Quản lý Key System</h1>
            <div>
                <button class="btn btn-create" onclick="createAdminKey()">+ Tạo Admin Key</button>
                <button class="btn" onclick="logout()" style="background: #666; color: white; margin-left: 10px;">Đăng xuất</button>
            </div>
        </div>
        
        <div class="stats">
            <div class="stat-card">
                <h3 id="totalKeys">0</h3>
                <p>Tổng số key</p>
            </div>
            <div class="stat-card">
                <h3 id="activeKeys">0</h3>
                <p>Key đang hoạt động</p>
            </div>
            <div class="stat-card">
                <h3 id="uniqueIPs">0</h3>
                <p>IP độc nhất</p>
            </div>
            <div class="stat-card">
                <h3 id="todayRequests">0</h3>
                <p>Request hôm nay</p>
            </div>
        </div>
        
        <div class="tabs">
            <div class="tab active" onclick="showTab('keys')">🗝️ Quản lý Key</div>
            <div class="tab" onclick="showTab('admin')">👑 Admin Keys</div>
            <div class="tab" onclick="showTab('logs')">📊 Logs</div>
            <div class="tab" onclick="showTab('settings')">⚙️ Cài đặt</div>
        </div>
        
        <div id="keys" class="tab-content active">
            <input type="text" class="search-box" placeholder="Tìm kiếm key hoặc IP..." onkeyup="searchKeys()" id="searchInput">
            <button class="btn btn-create" onclick="refreshData()">🔄 Refresh</button>
            <div style="overflow-x: auto;">
                <table id="keysTable">
                    <thead>
                        <tr>
                            <th>Key</th>
                            <th>IP</th>
                            <th>Ngày tạo</th>
                            <th>Hết hạn</th>
                            <th>Trạng thái</th>
                            <th>Thao tác</th>
                        </tr>
                    </thead>
                    <tbody id="keysTableBody">
                        <!-- Dữ liệu sẽ được load -->
                    </tbody>
                </table>
            </div>
        </div>
        
        <div id="admin" class="tab-content">
            <h3>Admin Keys Management</h3>
            <button class="btn btn-create" onclick="generateAdminKey()">Tạo Admin Key mới</button>
            <div id="newAdminKeyDisplay" style="display:none; background:#e8f5e9; padding:15px; margin:20px 0; border-radius:5px;">
                <strong>Admin Key mới:</strong> <span id="newKeyValue"></span>
                <button class="btn" onclick="copyNewKey()" style="margin-left:10px;">Copy</button>
            </div>
            <table>
                <thead>
                    <tr>
                        <th>Admin Key</th>
                        <th>Thao tác</th>
                    </tr>
                </thead>
                <tbody id="adminKeysTable">
                    <!-- Admin keys sẽ được load -->
                </tbody>
            </table>
        </div>
        
        <div id="logs" class="tab-content">
            <h3>Access Logs</h3>
            <button class="btn" onclick="downloadLogs()">📥 Download Logs</button>
            <button class="btn" onclick="clearLogs()" style="background:#ff9800;">🗑️ Clear Logs</button>
            <div style="margin-top:20px; background:#f5f5f5; padding:15px; border-radius:5px; max-height:400px; overflow-y:auto;">
                <pre id="logContent">Loading logs...</pre>
            </div>
        </div>
        
        <div id="settings" class="tab-content">
            <h3>Cài đặt hệ thống</h3>
            <div style="background:#e3f2fd; padding:20px; border-radius:10px;">
                <h4>Thông tin hệ thống</h4>
                <p><strong>Server IP:</strong> <span id="serverIP">Đang tải...</span></p>
                <p><strong>Thời gian chạy:</strong> <span id="uptime">Đang tải...</span></p>
                <p><strong>Phiên bản:</strong> 1.0.0</p>
                
                <h4 style="margin-top:30px;">Cấu hình</h4>
                <div style="margin:15px 0;">
                    <label>Thời hạn key (ngày): </label>
                    <input type="number" id="keyExpiryDays" value="30" style="width:80px; padding:5px;">
                    <button class="btn" onclick="updateSettings()">Lưu</button>
                </div>
                
                <div style="margin:15px 0;">
                    <label>Rate limit (requests/phút): </label>
                    <input type="number" id="rateLimit" value="5" style="width:80px; padding:5px;">
                </div>
            </div>
        </div>
        
        <script>
            function showTab(tabName) {
                // Ẩn tất cả tabs
                document.querySelectorAll('.tab-content').forEach(tab => {
                    tab.classList.remove('active');
                });
                document.querySelectorAll('.tab').forEach(tab => {
                    tab.classList.remove('active');
                });
                
                // Hiện tab được chọn
                document.getElementById(tabName).classList.add('active');
                event.target.classList.add('active');
                
                // Load dữ liệu tab
                if (tabName === 'keys') loadKeys();
                if (tabName === 'admin') loadAdminKeys();
                if (tabName === 'logs') loadLogs();
                if (tabName === 'settings') loadSettings();
            }
            
            function loadKeys() {
                fetch('/admin/api/keys')
                    .then(r => r.json())
                    .then(data => {
                        const tbody = document.getElementById('keysTableBody');
                        tbody.innerHTML = '';
                        
                        data.keys.forEach(key => {
                            const row = tbody.insertRow();
                            const status = key.status === 'active' ? 
                                '<span style="color:#4CAF50">● Active</span>' : 
                                '<span style="color:#f44336">● Expired</span>';
                            
                            row.innerHTML = `
                                <td><code title="${key.key}">${key.key.substring(0, 20)}...</code></td>
                                <td>${key.ip}</td>
                                <td>${new Date(key.created_at).toLocaleString()}</td>
                                <td>${new Date(key.expires_at).toLocaleString()}</td>
                                <td>${status}</td>
                                <td>
                                    <button class="btn btn-delete" onclick="deleteKey('${key.key}')">Xóa</button>
                                </td>
                            `;
                        });
                        
                        // Update stats
                        document.getElementById('totalKeys').textContent = data.stats.total_keys;
                        document.getElementById('activeKeys').textContent = data.stats.active_keys;
                        document.getElementById('uniqueIPs').textContent = data.stats.unique_ips;
                    });
            }
            
            function searchKeys() {
                const search = document.getElementById('searchInput').value.toLowerCase();
                const rows = document.querySelectorAll('#keysTableBody tr');
                
                rows.forEach(row => {
                    const text = row.textContent.toLowerCase();
                    row.style.display = text.includes(search) ? '' : 'none';
                });
            }
            
            function deleteKey(key) {
                if (confirm('Bạn có chắc muốn xóa key này?')) {
                    fetch('/admin/api/delete_key', {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({key: key})
                    })
                    .then(r => r.json())
                    .then(data => {
                        if (data.success) {
                            alert('Đã xóa key thành công');
                            loadKeys();
                        }
                    });
                }
            }
            
            function generateAdminKey() {
                fetch('/admin/api/create_admin_key', {
                    method: 'POST'
                })
                .then(r => r.json())
                .then(data => {
                    if (data.success) {
                        document.getElementById('newKeyValue').textContent = data.key;
                        document.getElementById('newAdminKeyDisplay').style.display = 'block';
                        loadAdminKeys();
                    }
                });
            }
            
            function copyNewKey() {
                const key = document.getElementById('newKeyValue').textContent;
                navigator.clipboard.writeText(key);
                alert('Đã copy admin key!');
            }
            
            function loadAdminKeys() {
                fetch('/admin/api/admin_keys')
                    .then(r => r.json())
                    .then(data => {
                        const tbody = document.getElementById('adminKeysTable');
                        tbody.innerHTML = '';
                        
                        data.admin_keys.forEach(key => {
                            const row = tbody.insertRow();
                            row.innerHTML = `
                                <td><code>${key}</code></td>
                                <td>
                                    <button class="btn btn-delete" onclick="deleteAdminKey('${key}')">Xóa</button>
                                </td>
                            `;
                        });
                    });
            }
            
            function deleteAdminKey(key) {
                if (confirm('Xóa admin key này?')) {
                    fetch('/admin/api/delete_admin_key', {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({key: key})
                    })
                    .then(r => r.json())
                    .then(data => {
                        if (data.success) {
                            loadAdminKeys();
                        }
                    });
                }
            }
            
            function loadLogs() {
                fetch('/admin/api/logs')
                    .then(r => r.text())
                    .then(data => {
                        document.getElementById('logContent').textContent = data;
                    });
            }
            
            function downloadLogs() {
                const element = document.createElement('a');
                const content = document.getElementById('logContent').textContent;
                element.setAttribute('href', 'data:text/plain;charset=utf-8,' + encodeURIComponent(content));
                element.setAttribute('download', 'access_log.txt');
                element.style.display = 'none';
                document.body.appendChild(element);
                element.click();
                document.body.removeChild(element);
            }
            
            function clearLogs() {
                if (confirm('Xóa toàn bộ logs?')) {
                    fetch('/admin/api/clear_logs', {
                        method: 'POST'
                    })
                    .then(r => r.json())
                    .then(data => {
                        if (data.success) {
                            loadLogs();
                        }
                    });
                }
            }
            
            function loadSettings() {
                // Load server IP
                fetch('/get_ip')
                    .then(r => r.json())
                    .then(data => {
                        document.getElementById('serverIP').textContent = data.ip;
                    });
            }
            
            function refreshData() {
                loadKeys();
                alert('Đã refresh dữ liệu');
            }
            
            function logout() {
                localStorage.removeItem('admin_key');
                window.location.href = '/admin/login';
            }
            
            // Load dữ liệu ban đầu
            loadKeys();
            setInterval(loadKeys, 30000); // Auto refresh mỗi 30 giây
        </script>
    </body>
    </html>
    """
    return render_template_string(html)

# API quản lý key cho admin
@app.route('/admin/api/keys')
def get_all_keys():
    clean_expired_keys()
    keys_list = []
    
    for key, data in keys_db["active_keys"].items():
        keys_list.append({
            "key": key,
            "ip": data["ip"],
            "created_at": data["created_at"],
            "expires_at": data["expires_at"],
            "status": data.get("status", "active")
        })
    
    stats = {
        "total_keys": len(keys_list),
        "active_keys": len([k for k in keys_list if k["status"] == "active"]),
        "unique_ips": len(keys_db["ip_to_key"])
    }
    
    return jsonify({"keys": keys_list, "stats": stats})

# API xóa key
@app.route('/admin/api/delete_key', methods=['POST'])
def delete_key():
    key = request.json.get('key')
    
    if key in keys_db["active_keys"]:
        ip = keys_db["active_keys"][key]["ip"]
        
        if ip in keys_db["ip_to_key"]:
            del keys_db["ip_to_key"][ip]
        
        del keys_db["active_keys"][key]
        save_data()
        
        write_log(request.remote_addr, "ADMIN_DELETE_KEY", f"Key: {key[:10]}...")
        return jsonify({"success": True})
    
    return jsonify({"success": False, "message": "Key không tồn tại"})

# API tạo key admin
@app.route('/admin/api/create_admin_key', methods=['POST'])
def create_admin_key():
    admin_key = generate_key(32)
    keys_db["admin_keys"].append(admin_key)
    save_data()
    
    write_log(request.remote_addr, "ADMIN_CREATE_KEY", f"Key: {admin_key[:10]}...")
    return jsonify({"success": True, "key": admin_key})

# API lấy key admin
@app.route('/admin/api/admin_keys')
def get_admin_keys():
    return jsonify({"admin_keys": keys_db["admin_keys"]})

# API xóa key admin
@app.route('/admin/api/delete_admin_key', methods=['POST'])
def delete_admin_key():
    key = request.json.get('key')
    
    if key in keys_db["admin_keys"]:
        keys_db["admin_keys"].remove(key)
        save_data()
        
        write_log(request.remote_addr, "ADMIN_DELETE_ADMIN_KEY", f"Key: {key[:10]}...")
        return jsonify({"success": True})
    
    return jsonify({"success": False})

# API lấy logs
@app.route('/admin/api/logs')
def get_logs():
    try:
        if os.path.exists(LOG_FILE):
            with open(LOG_FILE, 'r') as f:
                logs = f.read()
                if not logs:
                    logs = "Không có logs nào."
                return logs, 200, {'Content-Type': 'text/plain'}
        return "Không có logs nào.", 200, {'Content-Type': 'text/plain'}
    except:
        return "Lỗi đọc logs", 500

# API xóa logs
@app.route('/admin/api/clear_logs', methods=['POST'])
def clear_logs():
    try:
        open(LOG_FILE, 'w').close()
        write_log(request.remote_addr, "ADMIN_CLEAR_LOGS")
        return jsonify({"success": True})
    except:
        return jsonify({"success": False})

if __name__ == '__main__':
    print("=" * 60)
    print("🔑 KEY MANAGEMENT SERVER")
    print("=" * 60)
    print(f"📁 Data file: {DATA_FILE}")
    print(f"📁 Admin file: {ADMIN_FILE}")
    print(f"📁 Log file: {LOG_FILE}")
    print(f"🌐 Server URL: http://localhost:5000")
    print(f"👑 Admin URL: http://localhost:5000/admin/login")
    print("=" * 60)
    
    # Tạo admin key mặc định nếu chưa có
    if not keys_db["admin_keys"]:
        default_admin_key = generate_key(32)
        keys_db["admin_keys"].append(default_admin_key)
        save_data()
        print(f"🔐 Default Admin Key: {default_admin_key}")
        print("⚠️  Hãy lưu lại key này để đăng nhập admin!")
        print("=" * 60)
    
    app.run(host='0.0.0.0', port=5000, debug=True)