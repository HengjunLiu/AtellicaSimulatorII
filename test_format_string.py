#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
直接测试消息格式化字符串
"""

# 模拟logger中的格式化逻辑
message_type_str = "0x0303"
message_description = "Load/Unload Command request message"
interface_position_index = 1

# 应用格式化
message_desc = f"[{message_type_str}-{message_description}-IP{interface_position_index}]"

print("测试消息格式化字符串：")
print(f"结果：{message_desc}")

# 检查格式
if "-IP" in message_desc:
    print("✓ 格式正确：使用了'-IP'分隔符")
else:
    print("✗ 格式错误：未使用'-IP'分隔符")
    
# 检查是否没有额外空格
if " -" not in message_desc and "- " not in message_desc:
    print("✓ 格式正确：分隔符前后没有额外空格")
else:
    print("✗ 格式错误：分隔符前后有额外空格")
