#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试interface_position_index格式调整
"""

import os
import datetime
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

print("测试interface_position_index格式调整...\n")

# 测试Add Queue Request (0x0401) with IP2
# 注意：消息类型在第7-8字节，使用大端格式
# 正确的消息类型0x0401在十六进制中应该是"0104"
# 消息体从第18字节开始，第一个字节是interface_position_index
raw_data = "020015000a000a00010402019bdb47d1f2ff00414303"
logger.log_las_raw('SENT', raw_data)

# 再测试一个明确需要IP提取的消息类型 - Load/Unload Request (0x0303)
# 消息类型0x0303在十六进制中是"0303"
raw_data_0303 = "020015000a000a00030301019bdb47d1f2ff00414303"
logger.log_las_raw('SENT', raw_data_0303)

# 获取最新日志条目
today = datetime.datetime.now().strftime('%Y%m%d')
log_file = f"logs/las_module_{today}.log"

if os.path.exists(log_file):
    with open(log_file, 'r') as f:
        lines = f.readlines()
        
    # 获取最近的日志条目
    recent_line = lines[-1].strip()
    
    print("最新日志行：")
    print("-" * 100)
    print(recent_line)
    print("-" * 100)
    
    # 检查格式
    if "-IP" in recent_line:
        print("✓ 格式正确：使用了'-IP'分隔符")
    else:
        print("✗ 格式错误：未使用'-IP'分隔符")
        print(f"  期望：{'-IP'}")
        print(f"  实际：{recent_line}")
else:
    print(f"日志文件不存在: {log_file}")
