#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LAS模块 - uRAP协议服务端实现
"""

import socket
import threading
import struct
import time
import binascii

from las.protocol_mixin import URAPProtocolMixin
from las.connection_mixin import ConnectionMixin
from las.handler_mixin import MessageHandlerMixin


class LASServer(URAPProtocolMixin, ConnectionMixin, MessageHandlerMixin):
    """LAS服务器，实现uRAP协议"""
    
    def __init__(self, config_manager, logger, core):
        """初始化LAS服务器
        
        Args:
            config_manager: 配置管理器实例
            logger: 日志管理器实例
            core: 核心模拟逻辑实例
        """
        self.config_manager = config_manager
        self.logger = logger
        self.core = core
        
        # 配置信息
        self.config = config_manager.get_las_config()
        self.host = self.config.get('host', '0.0.0.0')
        self.port = self.config.get('port', 10001)
        
        # 服务器状态
        self.server_socket = None
        self.is_running = False
        self.connections = []
        self.connection_lock = threading.Lock()
        
        # 连接状态跟踪
        self.connection_states = {}  # 记录连接的创建时间和状态
        
        # Keep-Alive机制
        self.keep_alive_interval = self.config.get('keep_alive_interval', 15)  # 秒
        self.keep_alive_inactivity_timeout = self.config.get('keep_alive_inactivity_timeout', 15)  # 秒
        self.last_message_time = time.time()
        self.last_keep_alive_time = 0
        self.keep_alive_thread = None
        
        # 超时和重试机制
        self.ack_timeout = self.config.get('ack_timeout', 1)  # ACK/NACK超时时间
        self.max_ack_retries = self.config.get('max_ack_retries', 5)  # 最大ACK重试次数
        self.max_nack_retries = self.config.get('max_nack_retries', 3)  # 最大NACK重试次数
        
        # 响应消息超时配置
        self.timeouts = {
            'instrument_health': self.config.get('instrument_health_timeout', 20),
            'test_inventory': self.config.get('test_inventory_timeout', 20),
            'onboard_sample_info': self.config.get('onboard_sample_info_timeout', 20),
            'transfer_status': self.config.get('transfer_status_timeout', 20),
            'add_queue': self.config.get('add_queue_timeout', 20),
            'skip_queue': self.config.get('skip_queue_timeout', 20),
            'clear_queue': self.config.get('clear_queue_timeout', 20),
            'load_unload': self.config.get('load_unload_timeout', 600),
            'consumable_inventory': self.config.get('consumable_inventory_timeout', 20)
        }
        
        # 握手和初始化超时
        self.handshake_retry_period = self.config.get('handshake_retry_period', 30)  # 秒
        self.handshake_response_timeout = self.config.get('handshake_response_timeout', 20)  # 秒
        self.handshake_timeout = self.config.get('handshake_timeout', 60)  # 秒 - LAS连接后未发送handshake消息的超时时间
        self.initialization_wait_period = self.config.get('initialization_wait_period', 30)  # 秒
        self.initialization_complete_timeout = self.config.get('initialization_complete_timeout', 30)  # 秒
        self.analyzer_shaking_timeout = self.config.get('analyzer_shaking_timeout', 480)  # 秒
        
        # 消息跟踪和超时管理
        self.pending_messages = {}  # 跟踪等待响应的消息
        self.message_lock = threading.Lock()
        
        # 重试计数器
        self.retry_counts = {}  # 跟踪消息重试次数
        
        # 连接重置状态
        self.connection_reset_time = 0
        self.reset_in_progress = False
        
        # 序列ID管理
        self.sequence_id = 1
        self.sequence_lock = threading.Lock()
        
        # 会话状态管理
        self.CONVERSATION_STATUS_LISTENING = 'listening'
        self.CONVERSATION_STATUS_INITIALIZATION = 'initialization'
        self.CONVERSATION_STATUS_CONNECTED = 'connected'
        self.conversation_status = self.CONVERSATION_STATUS_LISTENING
        
        # 初始化阶段已处理的请求类型集合
        self.initialized_requests = {
            'clear_queue': set(),  # 存储已处理的Interface Position Index
            'transfer_status': set(),  # 存储已处理的Interface Position Index
            'instrument_health': False,
            'test_inventory': False,
            'onboard_sample_info': False,
            'consumable_inventory': False
        }
        
        # 等待ACK标志
        self._awaiting_handshake_ack = False
        self._awaiting_init_complete_ack = False
        
        # 手动操作相关
        # 按接口位置分离的pending请求队列，避免IP0和IP1的请求互相影响
        self.pending_requests = {
            0: [],  # IP0的请求队列
            1: []   # IP1的请求队列
        }
        self.ui = None
        
        # 请求超时设置（秒）
        # 协议要求：Load/Unload Command Response Timeout = 600秒 (10分钟)
        self.request_timeout = 600  # 10分钟超时
        
        # 已移除标本管理
        self.removed_samples = []  # 存储已手工移除的标本ID
        self.removed_samples_lock = threading.Lock()
        
        # 超时检查线程
        self.timeout_check_thread = None
        self.timeout_check_interval = 0.5  # 秒
        
        # 核心模块引用
        self.core = core
        
        # 消息类型常量
        self.MSG_TYPE_HANDSHAKE = 0x0001
        self.MSG_TYPE_ACK = 0x0000
        self.MSG_TYPE_KEEPALIVE = 0x0005
        self.MSG_TYPE_INSTRUMENT_HEALTH_REQUEST = 0x0201
        self.MSG_TYPE_INSTRUMENT_HEALTH_RESPONSE = 0x0202
        self.MSG_TYPE_TEST_INVENTORY_REQUEST = 0x0203
        self.MSG_TYPE_TEST_INVENTORY_RESPONSE = 0x0204
        self.MSG_TYPE_ONBOARD_SAMPLE_INFO_REQUEST = 0x0207
        self.MSG_TYPE_ONBOARD_SAMPLE_INFO_RESPONSE = 0x0208
        self.MSG_TYPE_TRANSFER_STATUS_REQUEST = 0x0209
        self.MSG_TYPE_TRANSFER_STATUS_RESPONSE = 0x020A
        self.MSG_TYPE_CONSUMABLE_INVENTORY_REQUEST = 0x020B
        self.MSG_TYPE_CONSUMABLE_INVENTORY_RESPONSE = 0x020C
        self.MSG_TYPE_INITIALIZATION_COMPLETE = 0x020D
        self.MSG_TYPE_LOAD_UNLOAD_REQUEST = 0x0303
        self.MSG_TYPE_LOAD_UNLOAD_RESPONSE = 0x0304
        self.MSG_TYPE_ADD_QUEUE_REQUEST = 0x0401
        self.MSG_TYPE_ADD_QUEUE_RESPONSE = 0x0402
        self.MSG_TYPE_SKIP_QUEUE_REQUEST = 0x0403
        self.MSG_TYPE_SKIP_QUEUE_RESPONSE = 0x0404
        self.MSG_TYPE_CLEAR_QUEUE_REQUEST = 0x0405
        self.MSG_TYPE_CLEAR_QUEUE_RESPONSE = 0x0406
        
        # 状态常量
        self.STATUS_GREEN = 1
        self.STATUS_YELLOW = 2
        self.STATUS_RED = 3
        
        self.logger.info(f"LASServer initialized, listening on {self.host}:{self.port}")
    
    # ==================== 通信状态管理辅助方法 ====================
    
    def _reset_conversation_state(self):
        """重置会话状态到监听模式
        
        重置会话状态标志、ACK等待标志和初始化请求集合。
        """
        self.conversation_status = self.CONVERSATION_STATUS_LISTENING
        self._awaiting_handshake_ack = False
        self._awaiting_init_complete_ack = False
        self.initialized_requests = {
            'clear_queue': set(),
            'transfer_status': set(),
            'instrument_health': False,
            'test_inventory': False,
            'onboard_sample_info': False,
            'consumable_inventory': False
        }
    
    def _clear_pending_messages(self):
        """清空待处理消息和重试计数"""
        with self.message_lock:
            self.pending_messages.clear()
            self.retry_counts.clear()
    
    def _close_all_connections(self, reason=""):
        """关闭所有TCP连接并清空连接状态
        
        Args:
            reason: 断连原因描述（用于日志）
        """
        with self.connection_lock:
            for conn in self.connections:
                try:
                    conn.close()
                    self.logger.info(f"Disconnected LAS TCP connection{f' due to {reason}' if reason else ''}")
                except Exception as e:
                    self.logger.error(f"Error closing connection: {str(e)}")
            self.connections.clear()
            self.connection_states.clear()
    
    def _restart_server_socket(self):
        """重新创建并绑定TCP服务器socket"""
        try:
            if self.server_socket:
                self.server_socket.close()
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.host, self.port))
            self.server_socket.listen(5)
            self.logger.info(f"LASServer restarted, listening on {self.host}:{self.port}")
        except Exception as e:
            self.logger.error(f"Failed to restart LASServer: {str(e)}")
    
    def _disconnect_reset_and_restart(self, reason=""):
        """完整的断连-重置-重启流程
        
        执行顺序：关闭连接 -> 清空消息 -> 重置状态 -> 等待 -> 重启socket -> 启动监听线程
        
        Args:
            reason: 断连原因描述（用于日志）
        """
        self._close_all_connections(reason)
        self._clear_pending_messages()
        self._reset_conversation_state()
        
        self.logger.info(f"Entering Wait Period Prior to Listening Mode: {self.keep_alive_inactivity_timeout} seconds")
        time.sleep(self.keep_alive_inactivity_timeout)
        
        self._restart_server_socket()
        
        accept_thread = threading.Thread(target=self._accept_connections, daemon=True)
        accept_thread.start()

    # ==================== 消息分发和状态机 ====================
    
    def _process_message(self, conn, addr, message, message_hex):
        """处理uRAP消息
        
        Args:
            conn: 连接 socket
            addr: 客户端地址
            message: uRAP消息
            message_hex: 消息的十六进制字符串表示
        """
        try:
            # 更新最后消息时间
            self.last_message_time = time.time()
            
            # 解析消息
            msg_header, msg_body, msg_footer = self._parse_message(message)
            
            if not msg_header:
                # 发送NACK
                self._send_ack(conn, 0, 0x01)  # 0x01 = Message Not Understood
                return
            
            # 记录接收到的原始消息
            extra_info = {
                'sequence_id': f"0x{msg_header['sequence_id']:04x}",
                'return_sequence_id': f"0x{msg_header['return_sequence_id']:04x}",
            }
            self.logger.log_las_raw('RECEIVED', message_hex, extra_info)
            
            # 记录接收到的消息
            self.logger.log_las(f"Received message from {addr[0]}:{addr[1]}: Type=0x{msg_header['message_type']:04x}, SeqID=0x{msg_header['sequence_id']:04x}, Content={message_hex}")
            
            # 处理ACK消息（任何状态下都必须能接收）
            message_type = msg_header['message_type']
            if message_type == self.MSG_TYPE_ACK:
                self._handle_ack(conn, msg_header, msg_body)
                return
            
            # 根据会话状态处理消息
            if self.conversation_status == self.CONVERSATION_STATUS_LISTENING:
                self._process_listening_state(conn, msg_header, msg_body, addr)
            elif self.conversation_status == self.CONVERSATION_STATUS_INITIALIZATION:
                self._process_initialization_state(conn, msg_header, msg_body, addr)
            elif self.conversation_status == self.CONVERSATION_STATUS_CONNECTED:
                self._process_connected_state(conn, msg_header, msg_body, addr)
                
        except Exception as e:
            self.logger.error(f"Error processing LAS message: {str(e)}")
            self.logger.log_las(f"Error processing message: {str(e)}")
    
    def _handle_ack(self, conn, header, body):
        """处理ACK消息
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
        """
        try:
            return_code = body[0] if body else 0x00
            return_seq_id = header['return_sequence_id']
            self.logger.log_las(f"Received ACK for SeqID=0x{return_seq_id:04x}, ReturnCode=0x{return_code:02x}")
            
            # 从待处理消息中移除已确认的消息
            with self.message_lock:
                if return_seq_id in self.pending_messages:
                    del self.pending_messages[return_seq_id]
                    self.logger.log_las(f"Removed completed message from pending list: SeqID=0x{return_seq_id:04x}")
            
            if return_code == 0x00:
                # 检查是否是对主动发送的握手消息的ACK
                if hasattr(self, '_awaiting_handshake_ack') and self._awaiting_handshake_ack:
                    # 记录初始化开始时间，用于检测初始化序列超时
                    self.initialization_start_time = time.time()
                    
                    # 收到对主动握手消息的ACK，切换到initialization状态
                    self.conversation_status = self.CONVERSATION_STATUS_INITIALIZATION
                    self._awaiting_handshake_ack = False
                    self.logger.info(f"Handshake completed, switching to {self.CONVERSATION_STATUS_INITIALIZATION} state")
                    self.logger.log_las(f"Handshake completed, switching to {self.CONVERSATION_STATUS_INITIALIZATION} state")
                    self.logger.info(f"Initialization sequence started. Must complete within {self.initialization_complete_timeout} seconds")
                    # 重置初始化请求集合
                    self.initialized_requests = {
                        'clear_queue': set(),
                        'transfer_status': set(),
                        'instrument_health': False,
                        'test_inventory': False,
                        'onboard_sample_info': False,
                        'consumable_inventory': False
                    }
                
                # 检查是否是对初始化完成消息的ACK
                # 只有当我们发送了Initialization Completed Message后，收到的ACK才会切换到connected状态
                elif self.conversation_status == self.CONVERSATION_STATUS_INITIALIZATION and hasattr(self, '_awaiting_init_complete_ack') and self._awaiting_init_complete_ack:
                    # 收到初始化完成消息的ACK，切换到connected状态
                    self.conversation_status = self.CONVERSATION_STATUS_CONNECTED
                    self._awaiting_init_complete_ack = False
                    self.logger.info(f"Initialization completed, switching to {self.CONVERSATION_STATUS_CONNECTED} state")
                    self.logger.log_las(f"Initialization completed, switching to {self.CONVERSATION_STATUS_CONNECTED} state")
            else:
                # NACK处理
                self.logger.warning(f"Received NACK for message: SeqID=0x{return_seq_id:04x}, ReturnCode=0x{return_code:02x}")
                # 检查NACK重试次数
                nack_count = self.retry_counts.get(return_seq_id, 0)
                if nack_count < self.max_nack_retries:
                    self.retry_counts[return_seq_id] = nack_count + 1
                    self.logger.info(f"NACK received, will retry (attempt {nack_count + 1}/{self.max_nack_retries})")
                else:
                    # 达到最大NACK重试次数，触发连接重置
                    self.logger.error(f"Max NACK retries reached for message: SeqID=0x{return_seq_id:04x}, initiating connection reset")
                    self._handle_connection_reset()
                
        except Exception as e:
            self.logger.error(f"Error handling LAS ACK: {str(e)}")
            self.logger.log_las(f"Error handling ACK: {str(e)}")
    
    # ==================== 会话状态处理 ====================
    
    def _process_listening_state(self, conn, header, body, addr):
        """处理监听状态下的消息
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
            addr: 客户端地址
        """
        message_type = header['message_type']
        
        # 只有握手消息是合法的
        if message_type == self.MSG_TYPE_HANDSHAKE:
            # 发送ACK
            self._send_ack(conn, header['sequence_id'], 0x00)  # 0x00 = ACK
            # 处理握手
            self._handle_handshake(conn, header, body)
        else:
            # 发送0x03 ACK，不处理其他消息
            self.logger.warning(f"Invalid message type {message_type} in listening state")
            self.logger.log_las(f"Invalid message type {message_type} in listening state")
            self._send_ack(conn, header['sequence_id'], 0x03)  # 0x03 = Message Type Not Supported
    
    def _process_initialization_state(self, conn, header, body, addr):
        """处理初始化状态下的消息
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
            addr: 客户端地址
        """
        message_type = header['message_type']
        
        # 检查是否为合法的初始化请求消息
        valid_init_messages = {
            self.MSG_TYPE_CLEAR_QUEUE_REQUEST,
            self.MSG_TYPE_INSTRUMENT_HEALTH_REQUEST,
            self.MSG_TYPE_TEST_INVENTORY_REQUEST,
            self.MSG_TYPE_ONBOARD_SAMPLE_INFO_REQUEST,
            self.MSG_TYPE_TRANSFER_STATUS_REQUEST,
            self.MSG_TYPE_CONSUMABLE_INVENTORY_REQUEST
        }
        
        if message_type in valid_init_messages:
            # 发送ACK
            self._send_ack(conn, header['sequence_id'], 0x00)  # 0x00 = ACK
            
            # 处理消息
            if message_type == self.MSG_TYPE_INSTRUMENT_HEALTH_REQUEST:
                self._handle_instrument_health_request(conn, header)
            elif message_type == self.MSG_TYPE_TEST_INVENTORY_REQUEST:
                self._handle_test_inventory_request(conn, header)
            elif message_type == self.MSG_TYPE_ONBOARD_SAMPLE_INFO_REQUEST:
                self._handle_onboard_sample_info_request(conn, header)
            elif message_type == self.MSG_TYPE_CONSUMABLE_INVENTORY_REQUEST:
                self._handle_consumable_inventory_request(conn, header)
            elif message_type == self.MSG_TYPE_TRANSFER_STATUS_REQUEST:
                self._handle_transfer_status_request(conn, header, body)
            elif message_type == self.MSG_TYPE_CLEAR_QUEUE_REQUEST:
                self._handle_clear_queue_request(conn, header, body)
            
            # 记录已处理的请求
            if message_type == self.MSG_TYPE_CLEAR_QUEUE_REQUEST:
                # 解析Interface Position Index
                ip_index = body[0] if body else 0
                self.initialized_requests['clear_queue'].add(ip_index)
            elif message_type == self.MSG_TYPE_TRANSFER_STATUS_REQUEST:
                # 解析Interface Position Index
                ip_index = body[0] if body else 0
                self.initialized_requests['transfer_status'].add(ip_index)
            elif message_type == self.MSG_TYPE_INSTRUMENT_HEALTH_REQUEST:
                self.initialized_requests['instrument_health'] = True
            elif message_type == self.MSG_TYPE_TEST_INVENTORY_REQUEST:
                self.initialized_requests['test_inventory'] = True
            elif message_type == self.MSG_TYPE_ONBOARD_SAMPLE_INFO_REQUEST:
                self.initialized_requests['onboard_sample_info'] = True
            elif message_type == self.MSG_TYPE_CONSUMABLE_INVENTORY_REQUEST:
                self.initialized_requests['consumable_inventory'] = True
            
            # 检查是否所有初始化请求都已处理完成
            if (len(self.initialized_requests['clear_queue']) >= 2 and 
                len(self.initialized_requests['transfer_status']) >= 2 and 
                self.initialized_requests['instrument_health'] and 
                self.initialized_requests['test_inventory'] and 
                self.initialized_requests['onboard_sample_info'] and 
                self.initialized_requests['consumable_inventory']):
                self._handle_initialization_complete(conn)
        else:
            # 发送0x03 ACK，不处理其他消息
            self.logger.warning(f"Invalid message type {message_type} in initialization state")
            self.logger.log_las(f"Invalid message type {message_type} in initialization state")
            self._send_ack(conn, header['sequence_id'], 0x03)  # 0x03 = Message Type Not Supported
    
    def _process_connected_state(self, conn, header, body, addr):
        """处理连接状态下的消息
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
            addr: 客户端地址
        """
        message_type = header['message_type']
        
        # 检查是否为合法的连接状态消息
        valid_connected_messages = {
            self.MSG_TYPE_KEEPALIVE,
            self.MSG_TYPE_ADD_QUEUE_REQUEST,
            self.MSG_TYPE_SKIP_QUEUE_REQUEST,
            self.MSG_TYPE_CLEAR_QUEUE_REQUEST,
            self.MSG_TYPE_LOAD_UNLOAD_REQUEST
        }
        
        if message_type in valid_connected_messages:
            # 发送ACK
            self._send_ack(conn, header['sequence_id'], 0x00)  # 0x00 = ACK
            
            # 处理消息
            if message_type == self.MSG_TYPE_KEEPALIVE:
                self._handle_keepalive(conn, header)
            elif message_type == self.MSG_TYPE_LOAD_UNLOAD_REQUEST:
                self._handle_load_unload_request(conn, header, body)
            elif message_type == self.MSG_TYPE_ADD_QUEUE_REQUEST:
                self._handle_add_queue_request(conn, header, body)
            elif message_type == self.MSG_TYPE_SKIP_QUEUE_REQUEST:
                self._handle_skip_queue_request(conn, header, body)
            elif message_type == self.MSG_TYPE_CLEAR_QUEUE_REQUEST:
                self._handle_clear_queue_request(conn, header, body)
        else:
            # 发送0x03 ACK，不处理其他消息
            self.logger.warning(f"Invalid message type {message_type} in connected state")
            self.logger.log_las(f"Invalid message type {message_type} in connected state")
            self._send_ack(conn, header['sequence_id'], 0x03)  # 0x03 = Message Type Not Supported
    
    # ==================== 握手和初始化 ====================
    
    def _handle_initialization_complete(self, conn):
        """处理初始化完成逻辑
        
        Args:
            conn: 连接 socket
        """
        try:
            # 检查IP0和IP1的锁定状态
            health_status = self.core.get_instrument_health()
            
            # 检查是否有IP处于locked状态
            if health_status['lock_ownership']:
                # 遍历所有接口位置，发送LOAD_UNLOAD_RESPONSE
                for i in range(health_status['interface_positions']):
                    lock_status = health_status['lock_ownership'][i] if i < len(health_status['lock_ownership']) else 2
                    # lock_ownership为1表示Locked by Instrument，需要发送LOAD_UNLOAD_RESPONSE
                    if lock_status == 1:
                        # 获取该IP上实际的样本ID
                        actual_sample_id = ""
                        # 检查core模块中是否有锁定的carrier信息
                        if hasattr(self.core, 'locked_carriers') and self.core.locked_carriers and i in self.core.locked_carriers:
                            carrier_info = self.core.locked_carriers[i]
                            if carrier_info and 'sample_id' in carrier_info:
                                actual_sample_id = carrier_info['sample_id']
                        # 发送响应消息，包含实际样本ID
                        self._send_load_unload_response(conn, i, actual_sample_id)
            
            # 发送初始化完成消息
            self._send_initialization_complete(conn)
            
            # 收到ACK后会切换到connected状态
            
        except Exception as e:
            self.logger.error(f"Error handling initialization complete: {str(e)}")
            self.logger.log_las(f"Error handling initialization complete: {str(e)}")
    
    def _handle_handshake(self, conn, header, body):
        """处理握手消息
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
        """
        try:
            # 解析握手消息体
            # 格式：Protocol Version (2) + Instrument Type (2) + Capability Version (2) + 
            #       Software Version (2) + Instrument ID (1) + FL + Instrument Serial # (n)
            if len(body) < 10:  # 最小握手消息体长度
                return
            
            protocol_version = struct.unpack_from('!H', body, 0)[0]
            instrument_type = struct.unpack_from('!H', body, 2)[0]
            capability_version = struct.unpack_from('!H', body, 4)[0]
            software_version = struct.unpack_from('!H', body, 6)[0]
            instrument_id = body[8]
            serial_len = body[9]
            
            if len(body) < 10 + serial_len:
                return
            
            instrument_serial = body[10:10+serial_len].decode('ascii')
            
            # 更新连接状态为handshake_received
            for conn_id, state in list(self.connection_states.items()):
                if state['conn'] == conn:
                    state['status'] = 'handshake_received'
                    state['last_activity'] = time.time()
                    break
            
            self.logger.info(f"LAS handshake received: ProtocolVersion=0x{protocol_version:04x}, "
                           f"InstrumentType=0x{instrument_type:04x}, Serial={instrument_serial}")
            self.logger.log_las(f"Handshake received: Protocol=0x{protocol_version:04x}, "
                               f"Type=0x{instrument_type:04x}, Serial={instrument_serial}")
            
            # 发送握手响应（注意：这里是响应LAS的握手请求，不是主动发送）
            # 第一步：向LAS回复正常的ACK应答消息
            # 注意：ACK已经在_process_listening_state中发送了
            
            # 第二步：模拟器主动向LAS发送一条HANDSHAKE消息
            # 使用LAS的sequence_id作为return_sequence_id，以便LAS识别为响应
            self._send_handshake_response(conn, header['sequence_id'])
            
            # 等待LAS的ACK，收到后会在_handle_ack中切换到initialization状态
            # 这里设置一个标志，用于在收到ACK时识别这是对我们主动发送的握手消息的响应
            self._awaiting_handshake_ack = True
            
        except Exception as e:
            self.logger.error(f"Error handling LAS handshake: {str(e)}")
            self.logger.log_las(f"Error handling handshake: {str(e)}")
    
    def _send_handshake_response(self, conn, return_sequence_id):
        """发送握手响应
        
        Args:
            conn: 连接 socket
            return_sequence_id: 返回序列ID
        """
        try:
            # 构建握手响应消息体
            protocol_version = int(self.config.get('protocol_version', '0x0330'), 16)
            instrument_type = int(self.config.get('instrument_type', '0x0001'), 16)
            capability_version = int(self.config.get('capability_version', '0x0104'), 16)
            software_version = int(self.config.get('software_version', '0x0100'), 16)
            instrument_id = int(self.config.get('instrument_id', '0xFF'), 16)
            instrument_serial = self.config.get('instrument_serial', 'ATELLICA')
            serial_len = len(instrument_serial)
            
            body = struct.pack(
                f'!H H H H c B {serial_len}s',
                protocol_version,
                instrument_type,
                capability_version,
                software_version,
                bytes([instrument_id]),
                serial_len,
                instrument_serial.encode('ascii')
            )
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_HANDSHAKE,
                body,
                return_sequence_id=return_sequence_id,
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{return_sequence_id:04x}",
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            # 记录发送的消息内容
            msg_hex = binascii.hexlify(message).decode('ascii')
            self.logger.info(f"LAS handshake response sent, SeqID=0x{sequence_id:04x}")
            self.logger.log_las(f"Handshake response sent, SeqID=0x{sequence_id:04x}, Content={msg_hex}")
            
        except Exception as e:
            self.logger.error(f"Error sending LAS handshake response: {str(e)}")
            self.logger.log_las(f"Error sending handshake response: {str(e)}")
    
    def _send_initialization_complete(self, conn):
        """发送初始化完成消息
        
        Args:
            conn: 连接 socket
        """
        try:
            # 初始化完成消息体为空
            body = b''
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_INITIALIZATION_COMPLETE,
                body,
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}"}
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 设置等待ACK标志
            self._awaiting_init_complete_ack = True
            
            # 发送消息
            conn.sendall(message)
            
            # 记录发送的消息内容
            msg_hex = binascii.hexlify(message).decode('ascii')
            self.logger.info(f"LAS initialization complete message sent, SeqID=0x{sequence_id:04x}")
            self.logger.log_las(f"Initialization complete sent, SeqID=0x{sequence_id:04x}, Content={msg_hex}")
            
        except Exception as e:
            self.logger.error(f"Error sending LAS initialization complete message: {str(e)}")
            self.logger.log_las(f"Error sending initialization complete: {str(e)}")
