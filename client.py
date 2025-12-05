import requests
import json
import os
import sys
from datetime import datetime

class KeyClient:
    def __init__(self, server_url="http://localhost:5000"):
        self.server_url = server_url
        self.key = None
        self.key_file = "my_key.txt"
    
    def get_ip(self):
        """Lấy IP của client"""
        try:
            response = requests.get(f"{self.server_url}/get_ip", timeout=5)
            return response.json().get("ip", "unknown")
        except:
            return "unknown"
    
    def load_key(self):
        """Đọc key từ file"""
        try:
            if os.path.exists(self.key_file):
                with open(self.key_file, "r") as f:
                    self.key = f.read().strip()
                return True
        except:
            pass
        return False
    
    def save_key(self, key):
        """Lưu key vào file"""
        try:
            with open(self.key_file, "w") as f:
                f.write(key)
            self.key = key
            return True
        except:
            return False
    
    def get_new_key(self):
        """Lấy key mới từ server"""
        try:
            print("Đang kết nối đến server...")
            response = requests.post(
                f"{self.server_url}/get_key",
                headers={'Content-Type': 'application/json'},
                timeout=10
            )
            
            data = response.json()
            
            if data.get("success"):
                key = data["key"]
                if self.save_key(key):
                    print(f"✅ Đã nhận key mới: {key}")
                    print(f"📁 Key đã được lưu vào: {self.key_file}")
                    return key
                else:
                    print("❌ Không thể lưu key vào file")
                    return None
            else:
                print(f"❌ Lỗi: {data.get('message', 'Không xác định')}")
                return None
                
        except requests.exceptions.ConnectionError:
            print("❌ Không thể kết nối đến server")
            print(f"⚠️  Hãy đảm bảo server đang chạy tại: {self.server_url}")
            return None
        except requests.exceptions.Timeout:
            print("❌ Kết nối timeout")
            return None
        except Exception as e:
            print(f"❌ Lỗi: {str(e)}")
            return None
    
    def check_key_status(self):
        """Kiểm tra trạng thái key"""
        if not self.key:
            print("❌ Chưa có key")
            return False
        
        print(f"\n📋 THÔNG TIN KEY HIỆN TẠI")
        print("=" * 40)
        print(f"🔑 Key: {self.key}")
        print(f"📁 File: {self.key_file}")
        print(f"🕐 Thời gian: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 40)
        return True
    
    def delete_key(self):
        """Xóa key hiện tại"""
        try:
            if os.path.exists(self.key_file):
                os.remove(self.key_file)
                self.key = None
                print("✅ Đã xóa key")
                return True
        except:
            print("❌ Không thể xóa file key")
        return False
    
    def show_menu(self):
        """Hiển thị menu"""
        while True:
            print("\n" + "=" * 50)
            print("🔧 CLIENT KEY MANAGEMENT TOOL")
            print("=" * 50)
            print(f"🌐 Server: {self.server_url}")
            print(f"🌐 IP của bạn: {self.get_ip()}")
            print("=" * 50)
            print("1. 🚀 Lấy key mới từ server")
            print("2. 📋 Xem key hiện tại")
            print("3. 🗑️  Xóa key hiện tại")
            print("4. 🔄 Kiểm tra kết nối server")
            print("5. 🚪 Thoát")
            print("=" * 50)
            
            choice = input("👉 Chọn chức năng (1-5): ").strip()
            
            if choice == "1":
                print("\n" + "=" * 50)
                print("🔄 ĐANG LẤY KEY MỚI...")
                print("=" * 50)
                self.get_new_key()
                input("\nNhấn Enter để tiếp tục...")
            
            elif choice == "2":
                if self.load_key():
                    self.check_key_status()
                else:
                    print("❌ Không tìm thấy key")
                input("\nNhấn Enter để tiếp tục...")
            
            elif choice == "3":
                if self.delete_key():
                    print("✅ Đã xóa key thành công")
                input("\nNhấn Enter để tiếp tục...")
            
            elif choice == "4":
                print("\n🔍 Kiểm tra kết nối...")
                try:
                    response = requests.get(f"{self.server_url}/", timeout=5)
                    if response.status_code == 200:
                        print("✅ Kết nối server thành công")
                    else:
                        print(f"⚠️  Server trả về mã lỗi: {response.status_code}")
                except Exception as e:
                    print(f"❌ Không thể kết nối đến server: {str(e)}")
                input("\nNhấn Enter để tiếp tục...")
            
            elif choice == "5":
                print("\n👋 Tạm biệt!")
                break
            
            else:
                print("❌ Lựa chọn không hợp lệ")
                input("\nNhấn Enter để tiếp tục...")

def main():
    print("🚀 KHỞI ĐỘNG CLIENT KEY TOOL")
    print("=" * 50)
    
    # Có thể thay đổi server URL tại đây
    server_url = "http://localhost:5000"
    
    # Hoặc lấy từ command line
    if len(sys.argv) > 1:
        server_url = sys.argv[1]
    
    client = KeyClient(server_url)
    
    # Tự động load key nếu có
    if client.load_key():
        print(f"✅ Đã tìm thấy key trong file: {client.key_file}")
    
    client.show_menu()

if __name__ == "__main__":
    main()