#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
uRAP协议混入类 - 消息解析、构建、校验和计算、ACK发送
"""

import struct
import time
import binascii

from exceptions import MessageParseError, ChecksumError


class URAPProtocolMixin:
    """uRAP协议解析和构建相关方法"""

    def _parse_message(self, message):
        """解析uRAP消息
        
        Args:
            message: uRAP消息
            
        Returns:
            tuple: (header, body, footer) 或 (None, None, None) 如果解析失败
        """
        try:
            # 消息格式：STX + Header + Body + Footer + ETX
            # Header: STX (1) + Message Length (2) + Sequence ID (2) + Return Sequence ID (2) + 
            #         Message Type (2) + Time Stamp (8) + Instrument ID (1)
            # Footer: Checksum (2) + ETX (1)
            
            if len(message) < 18:  # 最小消息长度
                return None, None, None
            
            # 解析消息头
            msg_len = struct.unpack_from('!H', message, 1)[0]
            sequence_id = struct.unpack_from('!H', message, 3)[0]
            return_sequence_id = struct.unpack_from('!H', message, 5)[0]
            message_type = struct.unpack_from('!H', message, 7)[0]
            timestamp = message[9:17]
            instrument_id = message[17]
            
            header = {
                'message_length': msg_len,
                'sequence_id': sequence_id,
                'return_sequence_id': return_sequence_id,
                'message_type': message_type,
                'timestamp': timestamp,
                'instrument_id': instrument_id
            }
            
            # 解析消息体和消息尾
            body_end = len(message) - 3  # 减去Checksum(2)和ETX(1)
            body = message[18:body_end]
            checksum = message[body_end:body_end+2]
            
            footer = {
                'checksum': checksum
            }
            
            # 验证消息长度
            if msg_len != len(message):
                self.logger.warning(f"LAS message length mismatch: expected {msg_len}, got {len(message)}")
                raise MessageParseError(f"Message length mismatch: expected {msg_len}, got {len(message)}")
            
            # 验证校验和
            calculated_checksum = self._calculate_checksum(message[0:body_end])
            if checksum != calculated_checksum:
                self.logger.warning(f"LAS message checksum mismatch: expected {checksum.hex()}, got {calculated_checksum.hex()}")
                raise ChecksumError(f"Checksum mismatch: expected {checksum.hex()}, got {calculated_checksum.hex()}")
            
            return header, body, footer
            
        except (MessageParseError, ChecksumError):
            return None, None, None
        except Exception as e:
            self.logger.error(f"Error parsing LAS message: {str(e)}")
            return None, None, None
    
    def _calculate_checksum(self, data):
        """计算校验和
        
        Args:
            data: 要计算校验和的数据
            
        Returns:
            bytes: 校验和（2字节）
        """
        # 计算二进制和，取模256，转换为2位十六进制ASCII字符串
        checksum = sum(data) % 256
        return f"{checksum:02X}".encode('ascii')
    
    def _build_message(self, message_type, body, return_sequence_id=0, track_message=False):
        """构建uRAP消息
        
        Args:
            message_type: 消息类型
            body: 消息体
            return_sequence_id: 返回序列ID
            track_message: 是否跟踪此消息以进行超时检查
            
        Returns:
            bytes: 完整的uRAP消息
        """
        # 获取序列ID
        with self.sequence_lock:
            sequence_id = self.sequence_id
            self.sequence_id = (self.sequence_id % 0xFFFF) + 1
        
        # 构建消息头
        current_time = self._get_current_timestamp()
        instrument_id = int(self.config.get('instrument_id', '0xFF'), 16)
        
        # 计算消息长度（STX + Header + Body + Footer + ETX）
        header_len = 1 + 2 + 2 + 2 + 2 + 8 + 1  # STX(1) + Header fields
        footer_len = 2 + 1  # Checksum(2) + ETX(1)
        msg_len = header_len + len(body) + footer_len
        
        # 构建消息头
        header = struct.pack(
            '!cH HHH 8sc',
            b'\x02',  # STX
            msg_len,
            sequence_id,
            return_sequence_id,
            message_type,
            current_time,
            bytes([instrument_id])
        )
        
        # 计算校验和（包含头和体，不包含尾）
        checksum_data = header + body  # 包含STX
        checksum = self._calculate_checksum(checksum_data)
        
        # 构建完整消息
        message = header + body + checksum + b'\x03'  # ETX
        
        # 跟踪消息以进行超时检查
        if track_message:
            with self.message_lock:
                self.pending_messages[sequence_id] = {
                    'message_type': message_type,
                    'message': message,
                    'send_time': time.time(),
                    'retries': 0
                }
        
        return message, sequence_id
    
    def _get_current_timestamp(self):
        """获取当前时间戳（8字节）
        
        Returns:
            bytes: 8字节时间戳，格式：年(2字节)+月(1)+日(1)+时(1)+分(1)+秒(1)+毫秒(2)
        """
        # 获取当前时间
        current = time.localtime()
        milliseconds = int((time.time() % 1) * 1000)
        
        # 构建时间戳各字段
        year = current.tm_year - 2000  # 从2000年开始计算
        month = current.tm_mon
        day = current.tm_mday
        hour = current.tm_hour
        minute = current.tm_min
        second = current.tm_sec
        
        # 按照uRAP协议格式打包：年(2字节)+月(1)+日(1)+时(1)+分(1)+秒(1)+毫秒(2)
        timestamp = struct.pack('!HBBBBBH', 
                               year, month, day, hour, minute, second, milliseconds)
        return timestamp
    
    def _send_ack(self, conn, sequence_id, return_code):
        """发送ACK/NACK消息
        
        Args:
            conn: 连接 socket
            sequence_id: 要确认的消息序列ID
            return_code: 0x00=ACK, 0x01=NACK, 0x03=Message Type Not Supported
        """
        try:
            # 构建ACK消息体
            body = bytes([return_code])
            
            # 构建完整消息
            message, _ = self._build_message(
                self.MSG_TYPE_ACK,
                body,
                return_sequence_id=sequence_id
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            ack_type = "ACK" if return_code == 0x00 else "NACK"
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{sequence_id:04x}",
                'return_code': f"0x{return_code:02x}"
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            # 记录日志
            ack_type = "ACK" if return_code == 0x00 else "NACK"
            self.logger.log_las(f"Sent {ack_type} for SeqID=0x{sequence_id:04x}, ReturnCode=0x{return_code:02x}")
            
        except Exception as e:
            self.logger.error(f"Error sending LAS ACK: {str(e)}")
            self.logger.log_las(f"Error sending ACK: {str(e)}")
