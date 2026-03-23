#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试interface_position_index提取功能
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

# 测试不同消息类型的hex数据，包含不同的interface_position_index
# 格式：(message_type_hex, raw_hex_data_with_ip_index, expected_ip_index)
test_cases = [
    # Transfer Status Request (0x0209) with IP0
    (0x0209, "020015000a000a00090200019bdb47d1f2ff00414303", 0x00),
    # Transfer Status Response (0x020A) with IP1
    (0x020A, "020015000a000a000A0201019bdb47d1f2ff00414303", 0x01),
    # Load/Unload Request (0x0303) with IP2
    (0x0303, "020015000a000a00030302019bdb47d1f2ff00414303", 0x02),
    # Load/Unload Response (0x0304) with IP3
    (0x0304, "020015000a000a00040303019bdb47d1f2ff00414303", 0x03),
    # Add Queue Request (0x0401) with IP4
    (0x0401, "020015000a000a00010404019bdb47d1f2ff00414303", 0x04),
    # Add Queue Response (0x0402) with IP5
    (0x0402, "020015000a000a00020405019bdb47d1f2ff00414303", 0x05),
    # Skip Queue Request (0x0403) with IP6
    (0x0403, "020015000a000a00030406019bdb47d1f2ff00414303", 0x06),
    # Skip Queue Response (0x0404) with IP7
    (0x0404, "020015000a000a00040407019bdb47d1f2ff00414303", 0x07),
    # Clear Queue Request (0x0405) with IP8
    (0x0405, "020015000a000a00050408019bdb47d1f2ff00414303", 0x08),
    # Clear Queue Response (0x0406) with IP9
    (0x0406, "020015000a000a00060409019bdb47d1f2ff00414303", 0x09),
    # Keepalive message (0x0005) - should not have IP
    (0x0005, "020015002d00000005001a011414203002ff444203", None),
]

print("开始测试interface_position_index提取功能...\n")

# 记录所有测试消息
for msg_type_hex, raw_data, expected_ip in test_cases:
    logger.log_las_raw('SENT', raw_data)

# 获取最新日志条目
today = datetime.datetime.now().strftime('%Y%m%d')
log_file = f"logs/las_module_{today}.log"

if os.path.exists(log_file):
    with open(log_file, 'r') as f:
        lines = f.readlines()
        
    # 获取最近的测试日志条目（最后11行，对应11个测试用例）
    recent_lines = lines[-11:]
    
    print("测试结果:")
    print("-" * 80)
    
    for i, (msg_type_hex, raw_data, expected_ip) in enumerate(test_cases):
        if i < len(recent_lines):
            log_line = recent_lines[i].strip()
            msg_type_str = f"0x{msg_type_hex:04X}"
            
            if expected_ip is not None:
                # 检查日志行是否包含预期的IP索引
                expected_ip_str = f"IP{expected_ip}"
                if expected_ip_str in log_line:
                    status = "✓ PASS"
                else:
                    status = "✗ FAIL"
                
                print(f"{status} {msg_type_str}: {log_line}")
                print(f"    Expected: IP{expected_ip}")
                if "✗" in status:
                    print(f"    Actual:   IP not found or incorrect")
            else:
                # 检查日志行是否不包含IP索引
                if "IP" in log_line:
                    status = "✗ FAIL"
                else:
                    status = "✓ PASS"
                
                print(f"{status} {msg_type_str}: {log_line}")
                print(f"    Expected: No IP index")
                if "✗" in status:
                    print(f"    Actual:   IP found in log line")
            
            print("-" * 80)
else:
    print(f"日志文件不存在: {log_file}")
