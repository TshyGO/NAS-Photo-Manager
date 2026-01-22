import sys
import io
import time
import os
import json
import base64
import threading
import queue
import logging
import uuid
import hashlib
import requests 
from datetime import datetime, timedelta, timezone
from PIL import Image, ExifTags, ImageOps
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv

# --- 0. 加载环境变量 ---
load_dotenv()

# --- 1. 强制输出 UTF-8 (解决控制台乱码) ---
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# --- 配置区域 (从环境变量读取) ---
API_KEY = os.getenv("API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "https://api.siliconflow.cn/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "Qwen/Qwen3-VL-235B-A22B-Thinking")

PHOTOS_DIR = os.getenv("PHOTOS_DIR", "/app/photos")
THUMBS_DIR = os.getenv("THUMBS_DIR", "/app/thumbnails")
DATA_FILE = os.getenv("DATA_FILE", "/app/data.json")
HOST_PORT = int(os.getenv("HOST_PORT", "1107"))
APP_ROOT = os.getenv("APP_ROOT", "/app")  # 定义应用根目录

# --- 2. 定义北京时间时区 (UTC+8) ---
CN_TZ = timezone(timedelta(hours=8))

# --- 3. 全局锁和队列 (核心修复) ---
data_lock = threading.Lock()  # 用于保护 data.json 的读写
file_queue = queue.Queue()    # 用于处理文件的队列

if not os.path.exists(THUMBS_DIR):
    os.makedirs(THUMBS_DIR)

app = Flask(__name__, static_folder=APP_ROOT)
CORS(app)

try:
    from openai import OpenAI
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
except ImportError as e:
    print(f"❌ 缺少依赖: {e}")
    sys.exit(1)

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

# --- 辅助函数：安全读写 JSON ---
def safe_read_data():
    """线程安全地读取数据"""
    with data_lock:
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ 读取 JSON 失败: {e}，将重置为空列表")
                return []
        return []

def safe_update_entry(new_entry=None, filename_to_update=None, update_data=None):
    """
    线程安全地更新数据。
    - 如果传入 new_entry: 添加新条目（如果不存在）。
    - 如果传入 filename_to_update & update_data: 更新现有条目。
    """
    with data_lock:
        current_data = []
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    current_data = json.load(f)
            except:
                current_data = []

        # 场景1: 添加新条目
        if new_entry:
            # 检查是否已存在 (根据 filename 或 file_url)
            exists = False
            for item in current_data:
                if item.get('file_url') == new_entry['file_url']:
                    exists = True
                    break
            if not exists:
                current_data.append(new_entry)
                # 按时间倒序排序
                current_data.sort(key=lambda x: x.get('timestamp', ''), reverse=True)

        # 场景2: 更新现有条目 (例如补全缩略图)
        if filename_to_update and update_data:
            url_suffix = f"/photos/{filename_to_update}"
            for item in current_data:
                if item.get('file_url', '').endswith(url_suffix):
                    item.update(update_data)
                    break
        
        # 写入文件
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(current_data, f, ensure_ascii=False, indent=2)

def generate_thumbnail(filename):
    """生成缩略图，返回缩略图的文件名"""
    src_path = os.path.join(PHOTOS_DIR, filename)
    thumb_path = os.path.join(THUMBS_DIR, filename)
    
    # 如果缩略图已存在且源文件没变，跳过
    if os.path.exists(thumb_path):
        return filename

    try:
        with Image.open(src_path) as img:
            img = ImageOps.exif_transpose(img) # 处理旋转
            img.thumbnail((400, 400)) # 压缩到 400px
            
            # 转换为 RGB (防止 PNG 透明通道导致 JPEG 保存失败)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
                
            img.save(thumb_path, "JPEG", quality=80)
            return filename
    except Exception as e:
        print(f"❌ 缩略图生成失败 {filename}: {e}")
        return None

def extract_exif(file_path):
    """提取拍摄时间、设备、地点"""
    exif_data = {"date": "未知日期", "device": "未知设备", "location": "未知地点"}
    try:
        img = Image.open(file_path)
        exif = img._getexif()
        if not exif:
            return exif_data

        # 解析 EXIF
        for tag, value in exif.items():
            tag_name = ExifTags.TAGS.get(tag, tag)
            
            if tag_name == "DateTimeOriginal":
                try:
                    dt = datetime.strptime(str(value), "%Y:%m:%d %H:%M:%S")
                    exif_data["date"] = dt.strftime("%Y-%m-%d %H:%M")
                except:
                    exif_data["date"] = str(value)
            
            elif tag_name == "Model":
                exif_data["device"] = str(value).strip()

        # 简单处理 GPS (如果需要更复杂的 GPS 转换可扩展)
        pass 

    except Exception as e:
        print(f"⚠️ EXIF 解析错误: {e}")
    
    return exif_data

def call_ai_analysis(image_path):
    """调用 SiliconFlow API 分析图片"""
    try:
        with open(image_path, "rb") as image_file:
            base64_image = base64.b64encode(image_file.read()).decode('utf-8')

        print(f"🤖 正在 AI 分析: {os.path.basename(image_path)}...", flush=True)
        
        start_time = time.time()
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}},
                    {"type": "text", "text": """
请分析这张图片，用JSON格式返回以下字段（不要使用Markdown代码块，直接返回纯JSON字符串）：
{
  "summary": "一句话标题（15字以内）",
  "description": "详细描述（50字以内，包含画面主体、环境、氛围）",
  "tags": ["标签1", "标签2", "标签3", "标签4"]
}
"""}
                ]
            }],
            temperature=0.7,
        )
        duration = time.time() - start_time
        content = response.choices[0].message.content.strip()
        
        # 清理可能存在的 Markdown 标记
        if content.startswith("```json"):
            content = content[7:]
        if content.endswith("```"):
            content = content[:-3]
            
        print(f"✅ AI 分析完成 ({duration:.1f}s): {content[:50]}...", flush=True)
        return json.loads(content.strip())
        
    except Exception as e:
        print(f"❌ AI 分析失败: {e}")
        return {
            "summary": "新上传图片",
            "description": "AI 分析暂时不可用",
            "tags": ["未分类"]
        }

def process_single_file(filename):
    """
    处理单个文件的核心逻辑：
    1. 检查是否已处理
    2. 生成缩略图 & EXIF
    3. 调用 AI
    4. 写入 JSON
    """
    file_path = os.path.join(PHOTOS_DIR, filename)
    file_url = f"/photos/{filename}"
    
    # 1. 检查是否已存在于数据中 (避免重复分析)
    current_data = safe_read_data()
    for item in current_data:
        if item['file_url'] == file_url:
            print(f"⏭️ 跳过已存在的: {filename}")
            # 即使跳过，也要确保缩略图存在
            generate_thumbnail(filename)
            return

    if not os.path.exists(file_path):
        return

    print(f"⚙️ 开始处理: {filename}")
    
    # 2. 基础处理
    thumb_name = generate_thumbnail(filename)
    thumb_url = f"/thumbnails/{thumb_name}" if thumb_name else file_url
    exif = extract_exif(file_path)
    file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
    size_str = f"{file_size_mb:.1f}MB"

    # 3. AI 分析
    ai_result = call_ai_analysis(file_path)

    # 4. 构建数据对象
    new_data = {
        "id": str(uuid.uuid4()),
        "file_url": file_url,
        "thumbnail": thumb_url,
        "filename": filename,
        "timestamp": datetime.now(CN_TZ).isoformat(),
        "date_taken": exif['date'],
        "device": exif['device'],
        "location": exif['location'],
        "size": size_str,
        "summary": ai_result.get('summary', '新图片'),
        "description": ai_result.get('description', '暂无描述'),
        "tags": ai_result.get('tags', []),
        "processed": True
    }

    # 5. 安全写入 (原子操作)
    safe_update_entry(new_entry=new_data)
    print(f"💾 数据已保存: {filename}")

# --- 消费者线程：处理队列 ---
def worker_thread():
    print("👷 后台处理线程已启动...")
    while True:
        try:
            filename = file_queue.get()
            if filename is None:
                break
            
            process_single_file(filename)
            time.sleep(2) 
            
            file_queue.task_done()
        except Exception as e:
            print(f"❌ 线程处理出错: {e}")

# --- 启动时扫描 ---
def initial_scan():
    print("🔍 正在执行启动扫描...", flush=True)
    if not os.path.exists(PHOTOS_DIR):
        os.makedirs(PHOTOS_DIR)
        return

    files = [f for f in os.listdir(PHOTOS_DIR) if f.lower().endswith(('.jpg', '.png', '.jpeg')) and not f.startswith('.')]
    
    existing_data = safe_read_data()
    processed_files = set(item['filename'] for item in existing_data)

    count = 0
    for f in files:
        if f not in processed_files:
            file_queue.put(f)
            count += 1
    
    if count > 0:
        print(f"📥 已添加 {count} 个未处理文件到队列")
    else:
        print("✅ 所有文件均已处理")

# --- Watchdog 处理器 ---
class AutoHandler(FileSystemEventHandler):
    def on_created(self, event):
        filename = os.path.basename(event.src_path)
        if not event.is_directory and filename.lower().endswith(('.jpg', '.png', '.jpeg')) and not filename.startswith('.'):
            print(f"⚡ [监测] 发现新文件: {filename} -> 加入队列", flush=True)
            file_queue.put(filename)

def start_watchdog():
    t = threading.Thread(target=worker_thread, daemon=True)
    t.start()
    initial_scan()
    observer = Observer()
    observer.schedule(AutoHandler(), path=PHOTOS_DIR, recursive=False)
    observer.start()
    print(f"🚀 服务已启动... 端口: {HOST_PORT}", flush=True)
    try:
        while True: time.sleep(1)
    except:
        observer.stop()
    observer.join()

# --- Flask 路由 (已修复 404 问题) ---

@app.route('/')
def index():
    """服务主页 index.html"""
    if os.path.exists(os.path.join(APP_ROOT, 'index.html')):
        return send_from_directory(APP_ROOT, 'index.html')
    return "<h1>后端运行正常，但未找到 index.html</h1>", 404

@app.route('/<path:filename>')
def serve_static_root(filename):
    """服务根目录下的其他静态文件 (JS, CSS等)"""
    return send_from_directory(APP_ROOT, filename)

@app.route('/photos/<path:filename>')
def serve_photo(filename):
    return send_from_directory(PHOTOS_DIR, filename)

@app.route('/thumbnails/<path:filename>')
def serve_thumbnail(filename):
    return send_from_directory(THUMBS_DIR, filename)

@app.route('/api/photos', methods=['GET'])
def get_photos():
    data = safe_read_data()
    return jsonify(data)

@app.route('/api/upload', methods=['POST'])
def upload_photo():
    if 'file' not in request.files:
        return jsonify({"error": "没有文件"}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "未选择文件"}), 400
    if file:
        filename = file.filename
        save_path = os.path.join(PHOTOS_DIR, filename)
        file.save(save_path)
        return jsonify({"success": True, "message": "上传成功"})

if __name__ == "__main__":
    wd_thread = threading.Thread(target=start_watchdog, daemon=True)
    wd_thread.start()
    app.run(host='0.0.0.0', port=HOST_PORT, debug=False, use_reloader=False)