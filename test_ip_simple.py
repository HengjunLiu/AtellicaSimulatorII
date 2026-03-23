#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简单测试interface_position_index提取功能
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

print("测试interface_position_index提取功能...\n")

# 使用实际日志中的格式，消息类型在第8-9字节（big-endian）
# 例如：完整消息头格式 - STX(1) + Length(2) + SequenceID(2) + ReturnSequenceID(2) + MessageType(2) + ...

# 测试1: 0x0303 (Load/Unload Request) with IP1
# 消息头：02 00 15 00 0a 00 0a 00 03 03 ... - 消息类型为0x0303
# 消息体：01 ... - interface_position_index为0x01
raw_data_0303 = "020015000a000a00030301019bdb47d1f2ff00414303"
logger.log_las_raw('SENT', raw_data_0303)

# 测试2: 0x0401 (Add Queue Request) with IP2
# 消息类型：0x0401
# 消息体：02 ... - interface_position_index为0x02
raw_data_0401 = "020015000a000a00010402019bdb47d1f2ff00414303"
logger.log_las_raw('SENT', raw_data_0401)

# 测试3: 0x0005 (Keepalive) - 不应包含IP
raw_data_0005 = "020015002d00000005001a011414203002ff444203"
logger.log_las_raw('SENT', raw_data_0005)

# 获取最新日志条目
today = datetime.datetime.now().strftime('%Y%m%d')
log_file = f"logs/las_module_{today}.log"

if os.path.exists(log_file):
    with open(log_file, 'r') as f:
        lines = f.readlines()
        
    # 获取最近的3条日志
    recent_lines = lines[-3:]
    
    print("最近3条日志：")
    print("-" * 100)
    for line in recent_lines:
        print(line.strip())
    print("-" * 100)
    
    # 检查结果
    print("\n检查结果：")
    for line in recent_lines:
        if "0x0303" in line:
            if "IP1" in line:
                print("✓ 0x0303 消息类型正确提取 IP1")
            else:
                print("✗ 0x0303 消息类型未正确提取 IP1")
        elif "0x0401" in line:
            if "IP2" in line:
                print("✓ 0x0401 消息类型正确提取 IP2")
            else:
                print("✗ 0x0401 消息类型未正确提取 IP2")
        elif "0x0005" in line:
            if "IP" not in line:
                print("✓ 0x0005 消息类型未包含 IP（正确）")
            else:
                print("✗ 0x0005 消息类型不应包含 IP")
else:
    print(f"日志文件不存在: {log_file}")
