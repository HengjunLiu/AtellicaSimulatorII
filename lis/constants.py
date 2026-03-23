#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LIS 协议常量 - ASTM 协议字符和记录类型
"""


class ASTMChars:
    """ASTM 协议控制字符"""
    ENQ = b'\x05'       # Enquiry - 请求开始传输
    ACK = b'\x06'       # Acknowledge - 确认
    NAK = b'\x15'       # Negative Acknowledge - 否认
    EOT = b'\x04'       # End of Transmission - 传输结束
    STX = b'\x02'       # Start of Text - 文本开始
    ETX = b'\x03'       # End of Text - 文本结束
    ETB = b'\x17'       # End of Transmission Block - 传输块结束
    CR = b'\x0d'        # Carriage Return
    LF = b'\x0a'        # Line Feed


class ASTMSeparators:
    """ASTM 记录分隔符"""
    RECORD_SEP = '\x0d'     # 记录分隔符（CR）
    FIELD_SEP = '|'         # 字段分隔符
    COMPONENT_SEP = '^'     # 组件分隔符
    REPEAT_SEP = '~'        # 重复分隔符
    ESCAPE_SEP = '\\'       # 转义分隔符


class ASTMRecordType:
    """ASTM 记录类型"""
    HEADER = 'H'
    PATIENT = 'P'
    ORDER = 'O'
    RESULT = 'R'
    COMMENT = 'C'
    TERMINATOR = 'L'
    QUERY = 'Q'
