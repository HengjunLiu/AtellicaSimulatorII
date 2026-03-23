#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试十六进制数据格式化功能
"""

# 导入日志管理器
from logger.logger import Logger
from unittest.mock import MagicMock

# 创建模拟配置管理器
mock_config_manager = MagicMock()
mock_config_manager.get_logger_config.return_value = {
    'log_dir': 'logs',
    'level': 'INFO',
    'console_output': False,
    'file_output': True,
    'backup_count': 7
}

# 创建日志管理器实例
logger = Logger(mock_config_manager)

# 测试数据
raw_hex_data = "020015003000000005001a011414203302ff453103"
print(f"原始数据: {raw_hex_data}")

# 应用格式化逻辑
formatted_data = ' '.join(raw_hex_data[i:i+2] for i in range(0, len(raw_hex_data), 2))
print(f"格式化后: {formatted_data}")

# 调用日志方法记录数据
logger.log_las_raw('SENT', raw_hex_data)
print("\n日志记录完成，检查最新日志条目...")

# 读取最新日志条目
import os
import datetime
today = datetime.datetime.now().strftime('%Y%m%d')
log_file = f"logs/las_module_{today}.log"

if os.path.exists(log_file):
    with open(log_file, 'r') as f:
        lines = f.readlines()
        if lines:
            latest_line = lines[-1]
            print(f"最新日志行: {latest_line.strip()}")
        else:
            print("日志文件为空")
else:
    print(f"日志文件不存在: {log_file}")
