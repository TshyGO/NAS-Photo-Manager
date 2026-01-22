# 🖼️ NAS 智能照片管理系统 (PeterYan Photography)

一个基于 AI 自动分析的 NAS 照片管理与展示系统，支持自动生成图片描述、多主题切换、响应式前端展示。

---

## ✨ 核心功能

### 🤖 AI 智能分析
- 自动调用 **Qwen3-VL-235B-A22B-Thinking** 视觉语言模型
- 为每张图片生成一句话标题、详细描述和智能标签
- 基于 SiliconFlow API，支持替换为其他 OpenAI 兼容模型

### 📂 自动化文件处理
- 使用 **Watchdog** 实时监控照片目录
- 新图片自动入队、线程安全处理
- 自动提取 EXIF 元数据（拍摄时间、设备型号）
- 自动生成 400×400 像素缩略图

### 🎨 现代化前端界面
- 基于 **React 18 + TailwindCSS + Framer Motion**
- 响应式设计，完美适配手机和桌面
- 四种精美主题：Dark / Gemini(科幻渐变) / Doraemon / Van Gogh
- 灯箱查看器支持手势滑动翻页

### 💬 社交互动
- 点赞功能
- 评论系统（支持回复）
- 一键下载原图

---

## 📁 项目结构

```
NAS_Photo_Project_Dev/
├── auto_manager.py   # Python 后端主程序 (Flask + AI + 文件监控)
├── index.html        # 前端单页应用 (React)
├── start.sh          # Docker 容器启动脚本
└── README.md         # 项目文档
```

**运行时目录结构（容器内）：**
```
/app/
├── auto_manager.py
├── index.html
├── photos/           # 原始照片存储目录
├── thumbnails/       # 自动生成的缩略图目录
├── data.json         # 照片元数据存储
└── log.txt           # 运行日志
```

---

## 🛠️ 环境依赖

### Python 依赖
| 包名 | 用途 |
|------|------|
| Flask | Web 服务器框架 |
| flask-cors | 跨域支持 |
| openai | SiliconFlow API 客户端 |
| watchdog | 文件系统监控 |
| Pillow | 图像处理（EXIF、缩略图） |
| requests | HTTP 请求 |
| pytz | 时区处理 |

### 前端依赖（CDN 引入）
- React 18 + ReactDOM
- Babel (JSX 编译)
- TailwindCSS
- Framer Motion (动画库)
- Google Fonts (Cinzel, Inter, Playfair Display)

---

## 🚀 运行方法

### 方式一：Docker 部署（推荐）

1. **准备 Docker 镜像**：确保镜像包含 Python 3.x 环境

2. **运行容器**：
   ```bash
   docker run -d \
     -p 1107:1107 \
     -v /path/to/your/photos:/app/photos \
     -v /path/to/data:/app/data.json \
     --name photo-manager \
     your-image-name
   ```

3. **访问服务**：打开浏览器访问 `http://your-nas-ip:1107`

### 方式二：本地开发运行

1. **安装依赖**：
   ```bash
   pip install flask flask-cors openai watchdog pillow requests pytz
   ```

2. **修改目录配置**（`auto_manager.py` 第 26-30 行）：
   ```python
   PHOTOS_DIR = "./photos"      # 修改为本地路径
   THUMBS_DIR = "./thumbnails"
   DATA_FILE = "./data.json"
   APP_ROOT = "./"
   ```

3. **配置 API 密钥**（第 22-24 行）：
   ```python
   API_KEY = "your-siliconflow-api-key"
   BASE_URL = "https://api.siliconflow.cn/v1"
   MODEL_NAME = "Qwen/Qwen3-VL-235B-A22B-Thinking"
   ```

4. **启动服务**：
   ```bash
   python auto_manager.py
   ```

5. **访问**：浏览器打开 `http://localhost:1107`

---

## ⚙️ 配置说明

### API 配置
在 `auto_manager.py` 顶部修改以下变量：
```python
API_KEY = "your-api-key"                    # SiliconFlow API 密钥
BASE_URL = "https://api.siliconflow.cn/v1"  # API 端点
MODEL_NAME = "Qwen/Qwen3-VL-235B-A22B-Thinking"  # 模型名称
HOST_PORT = 1107                             # 服务端口
```

### 支持的图片格式
- JPG / JPEG
- PNG

---

## 📡 API 接口

| 端点 | 方法 | 说明 |
|------|------|------|
| `/` | GET | 主页（index.html） |
| `/photos/<filename>` | GET | 获取原始照片 |
| `/thumbnails/<filename>` | GET | 获取缩略图 |
| `/api/photos` | GET | 获取所有照片元数据 |
| `/api/upload` | POST | 上传新照片 |

---

## 📖 使用流程

1. **上传照片**：将照片复制到 `/app/photos` 目录或使用 API 上传
2. **自动处理**：系统检测到新文件后自动：
   - 提取 EXIF 信息
   - 生成缩略图
   - 调用 AI 分析图片内容
   - 保存元数据到 `data.json`
3. **前端浏览**：访问 Web 界面查看、筛选、互动

---

## 🎨 主题预览

| 主题 | 风格描述 |
|------|----------|
| **Dark** | 经典深色模式，适合夜间浏览 |
| **Gemini** | 科幻风格，星空渐变背景，流光动画 |
| **Doraemon** | 哆啦A梦配色，活泼可爱 |
| **Van Gogh** | 梵高星空风格，艺术氛围 |

---

## 📝 开发说明

### 数据结构 (`data.json`)
```json
[
  {
    "id": "uuid-string",
    "file_url": "/photos/example.jpg",
    "thumbnail": "/thumbnails/example.jpg",
    "filename": "example.jpg",
    "timestamp": "2024-01-22T12:00:00+08:00",
    "date_taken": "2024-01-15 14:30",
    "device": "iPhone 15 Pro",
    "location": "未知地点",
    "size": "3.5MB",
    "summary": "城市夜景",
    "description": "繁华都市的霓虹灯光在夜幕下闪烁",
    "tags": ["城市", "夜景", "建筑"],
    "processed": true
  }
]
```

---

## 🔒 注意事项

1. **API 密钥安全**：生产环境请使用环境变量管理 API 密钥
2. **存储空间**：缩略图会占用额外存储，定期清理无用数据
3. **并发限制**：AI 分析有速率限制，大批量导入时注意间隔

---

## 📄 许可证

MIT License

---

## 🙏 致谢

- [SiliconFlow](https://siliconflow.cn) - 提供 AI 视觉模型 API
- [React](https://react.dev) - 前端框架
- [TailwindCSS](https://tailwindcss.com) - CSS 框架
- [Framer Motion](https://www.framer.com/motion/) - 动画库
