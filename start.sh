#!/bin/bash

# 1. 设置系统时区为上海，确保日志时间正确
export TZ=Asia/Shanghai

# 2. 确保日志文件存在
touch /app/log.txt

# 3. 安装依赖 (确保有 pytz)
echo "--- Installing dependencies ---" >> /app/log.txt
pip install openai watchdog pillow flask flask-cors requests pytz python-dotenv >> /app/log.txt 2>&1

# 4. 运行主程序
echo "--- Starting main Python script at $(date) ---" >> /app/log.txt
python /app/auto_manager.py >> /app/log.txt 2>&1

# 5. 保底
tail -f /dev/null