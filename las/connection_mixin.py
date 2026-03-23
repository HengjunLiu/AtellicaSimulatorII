#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
连接管理混入类 - TCP连接生命周期、Keep-Alive、超时检查
"""

import socket
import struct
import threading
import time
import binascii


class ConnectionMixin:
    """TCP连接管理相关方法"""

    def _keep_alive_loop(self, conn):
        """Keep-Alive循环

        Args:
            conn: 连接 socket
        """
        while self.is_running:
            try:
                time.sleep(1)

                current_time = time.time()
                time_since_last_msg = current_time - self.last_message_time
                time_since_keepalive = current_time - self.last_keep_alive_time

                # 检查是否有待处理的Keep-Alive消息（防止重复发送）
                has_pending_keepalive = False
                with self.message_lock:
                    for msg_info in self.pending_messages.values():
                        if msg_info['message_type'] == self.MSG_TYPE_KEEPALIVE:
                            has_pending_keepalive = True
                            break

                # 只有当conversation_status为"connected"、距离上次收到消息超过keep_alive_interval、
                # 且没有待处理的Keep-Alive消息时，才发送新的Keep-Alive消息
                if (self.conversation_status == self.CONVERSATION_STATUS_CONNECTED and
                    time_since_last_msg >= self.keep_alive_interval and
                    not has_pending_keepalive):
                    # 发送Keep-Alive消息
                    self._send_keepalive(conn)
                    self.last_keep_alive_time = current_time

            except Exception as e:
                if self.is_running:
                    self.logger.error(f"Error in Keep-Alive loop: {str(e)}")
                break
    
    def _send_keepalive(self, conn):
        """发送Keep-Alive消息
        
        Args:
            conn: 连接 socket
        """
        try:
            # Keep-Alive消息体为空
            body = b''
            
            # 构建完整消息，启用消息跟踪以便检测超时
            message, sequence_id = self._build_message(
                self.MSG_TYPE_KEEPALIVE,
                body,
                track_message=True  # 启用消息跟踪以检测Keep-Alive响应超时
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}"}
            self.logger.log_las_raw('SENT', message_hex, extra_info)
        
            # 发送消息
            conn.sendall(message)
            
            self.logger.info(f"LAS Keep-Alive message sent, SeqID=0x{sequence_id:04x}")
            self.logger.log_las(f"Keep-Alive sent, SeqID=0x{sequence_id:04x}")
            
        except Exception as e:
            self.logger.error(f"Error sending LAS Keep-Alive: {str(e)}")
            self.logger.log_las(f"Error sending Keep-Alive: {str(e)}")
    
    def _handle_keepalive(self, conn, header):
        """处理Keep-Alive消息
        
        Args:
            conn: 连接 socket
            header: 消息头
        """
        self.logger.info(f"LAS Keep-Alive received, SeqID=0x{header['sequence_id']:04x}")
        self.logger.log_las(f"Keep-Alive received, SeqID=0x{header['sequence_id']:04x}")
    
    def start(self):
        """启动LAS服务器"""
        if self.is_running:
            self.logger.warning("LASServer is already running")
            return
        
        try:
            # 创建TCP服务器 socket
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind((self.host, self.port))
            self.server_socket.listen(5)
            
            self.is_running = True
            self.logger.info(f"LASServer started, listening on {self.host}:{self.port}")
            
            # 启动接受连接的线程
            # 注意：Wait Period Prior to Initiating Handshake (LAS)是LAS端的等待时间，不是仪器端
            # 仪器端应该立即进入监听状态，准备接收LAS的Handshake消息
            accept_thread = threading.Thread(target=self._accept_connections, daemon=True)
            accept_thread.start()
            
            # 启动消息超时检查线程
            self.timeout_check_thread = threading.Thread(target=self._run_timeout_check, daemon=True)
            self.timeout_check_thread.start()
            
            # 启动pending请求超时检查线程
            self._start_pending_request_timeout_checker()
            
            # 启动等待期线程（后台执行，不阻塞UI）
            wait_thread = threading.Thread(target=self._wait_period, daemon=True)
            wait_thread.start()
            
        except Exception as e:
            self.logger.error(f"Failed to start LASServer: {str(e)}")
            self.is_running = False
    
    def _wait_period(self):
        """等待期执行方法"""
        # 1. Wait Period Prior to Entering Listening Mode - 15秒
        self.logger.info(f"Entering Wait Period Prior to Listening Mode: {self.keep_alive_inactivity_timeout} seconds")
        time.sleep(self.keep_alive_inactivity_timeout)
        self.logger.info("Wait Period completed, ready for connections")
    
    def stop(self):
        """停止LAS服务器"""
        if not self.is_running:
            return
        
        self.is_running = False
        
        try:
            # 关闭所有连接
            with self.connection_lock:
                for conn in self.connections:
                    conn.close()
                self.connections.clear()
            
            # 关闭服务器 socket
            if self.server_socket:
                self.server_socket.close()
                self.server_socket = None
            
            self.logger.info("LASServer stopped")
        except Exception as e:
            self.logger.error(f"Error stopping LASServer: {str(e)}")
    
    def _accept_connections(self):
        """接受客户端连接"""
        while self.is_running:
            try:
                conn, addr = self.server_socket.accept()
                connection_id = f"{addr[0]}:{addr[1]}:{int(time.time())}"
                
                with self.connection_lock:
                    self.connections.append(conn)
                    # 记录连接状态
                    self.connection_states[connection_id] = {
                        'conn': conn,
                        'addr': addr,
                        'created_time': time.time(),
                        'status': 'connected',  # connected, handshake_received, initialized
                        'last_activity': time.time()
                    }
                
                self.logger.info(f"LAS connection established from {addr[0]}:{addr[1]}, ConnectionID={connection_id}")
                self.logger.log_las(f"Connection established: {addr[0]}:{addr[1]}, ConnectionID={connection_id}")
                
                # 为每个连接创建处理线程
                conn_thread = threading.Thread(
                    target=self._handle_connection,
                    args=(conn, addr, connection_id),
                    daemon=True
                )
                conn_thread.start()
                
            except socket.error as e:
                if self.is_running:
                    self.logger.error(f"Error accepting LAS connection: {str(e)}")
                break
            except Exception as e:
                self.logger.error(f"Unexpected error in LAS accept thread: {str(e)}")
    
    def _handle_connection(self, conn, addr, connection_id):
        """处理单个连接
        
        Args:
            conn: 连接 socket
            addr: 客户端地址
            connection_id: 连接ID
        """
        buffer = b''
        
        try:
            # 重置最后消息时间
            self.last_message_time = time.time()
            self.last_keep_alive_time = 0
            
            # 启动Keep-Alive线程
            self.keep_alive_thread = threading.Thread(target=self._keep_alive_loop, args=(conn,), daemon=True)
            self.keep_alive_thread.start()
            
            while self.is_running:
                # 接收数据
                data = conn.recv(4096)
                if not data:
                    # LAS端因超时断连
                    self.logger.warning(f"LAS connection closed by LAS side (timeout), ConnectionID={connection_id}")
                    
                    # 2. 若LAS端因超时断连，仪器同步执行断连 + 重置 + 重启监听
                    self.logger.info("LAS timeout detected, initiating disconnect-reset-restart sequence")
                    self._disconnect_reset_and_restart(reason="LAS timeout")
                    self.logger.info("LAS timeout handling completed. Waiting for LAS to reconnect.")
                    break
                
                # 重置最后消息时间
                self.last_message_time = time.time()
                
                buffer += data
                
                # 处理缓冲区中的消息
                while True:
                    # 查找消息起始标志 STX (0x02)
                    stx_pos = buffer.find(b'\x02')
                    if stx_pos == -1:
                        break
                    
                    # 检查是否有足够字节读取消息长度 (STX + 2 bytes length)
                    if len(buffer) < stx_pos + 3:
                        break
                    
                    # 读取消息长度 (2 bytes after STX, total bytes including STX)
                    message_length = struct.unpack_from('!H', buffer, stx_pos + 1)[0]                    
                    # 检查是否有足够字节读取完整消息
                    if len(buffer) < stx_pos + message_length:
                        break
                    
                    # 提取完整消息
                    message = buffer[stx_pos:stx_pos + message_length]                    
                    # 验证最后一个字节是否为 ETX (0x03)
                    if message[-1:] != b'\x03':
                        # 无效消息，跳过
                        buffer = buffer[stx_pos + 1:]
                        continue
                    
                    # 更新缓冲区，移除已处理的消息
                    buffer = buffer[stx_pos + message_length:]
                    # 记录接收的原始数据
                    message_hex = binascii.hexlify(message).decode('ascii')
                    
                    try:
                        # 处理消息，传递原始十六进制数据用于日志记录
                        self._process_message(conn, addr, message, message_hex)
                    except Exception as e:
                        # 1. 若为仪器自身故障，标记业务执行失败
                        self.logger.error(f"Instrument internal error processing business message: {str(e)}")
                        self.logger.error(f"Marking business execution as failed due to internal error")
                        
                        # 发送NACK消息，表示消息处理失败
                        try:
                            # 解析消息头以获取sequence_id
                            msg_header, _, _ = self._parse_message(message)
                            if msg_header:
                                self._send_ack(conn, msg_header['sequence_id'], 0x01)  # 0x01 = NACK
                        except Exception as ack_error:
                            self.logger.error(f"Error sending NACK: {str(ack_error)}")
                    
        except socket.error as e:
            self.logger.error(f"LAS connection error with {addr[0]}:{addr[1]}: {str(e)}")
        except Exception as e:
            self.logger.error(f"Unexpected error handling LAS connection from {addr[0]}:{addr[1]}: {str(e)}")
        finally:
            # 清理连接
            with self.connection_lock:
                if conn in self.connections:
                    self.connections.remove(conn)
                
                # 从连接状态中移除
                for conn_id, state in list(self.connection_states.items()):
                    if state['conn'] == conn:
                        del self.connection_states[conn_id]
                        break
            
            try:
                conn.close()
            except:
                pass
            
            self.logger.info(f"LAS connection closed with {addr[0]}:{addr[1]}, ConnectionID={connection_id}")
            self.logger.log_las(f"Connection closed: {addr[0]}:{addr[1]}, ConnectionID={connection_id}")
    
    def _run_timeout_check(self):
        """运行超时检查，处理消息超时和重试逻辑"""
        try:
            while self.is_running:
                try:
                    time.sleep(self.timeout_check_interval)
                    current_time = time.time()
                    
                    # 检查待处理消息的超时情况
                    with self.message_lock:
                        expired_messages = []
                        for seq_id, msg_info in list(self.pending_messages.items()):
                            # 根据消息类型确定超时时间
                            timeout = self.ack_timeout  # 默认使用ACK超时
                            
                            # 检查消息是否超时
                            if current_time - msg_info['send_time'] > timeout:
                                expired_messages.append(seq_id)
                        
                        # 处理超时消息
                        for seq_id in expired_messages:
                            if seq_id in self.pending_messages:
                                msg_info = self.pending_messages[seq_id]
                                self.logger.warning(f"Message timeout detected: SeqID=0x{seq_id:04x}, Type=0x{msg_info['message_type']:04x}")
                                
                                # 检查是否为Keep-Alive消息
                                if msg_info['message_type'] == self.MSG_TYPE_KEEPALIVE:
                                    # Keep-Alive消息的特殊处理
                                    self.logger.info(f"Keep-Alive message timeout detected: SeqID=0x{seq_id:04x}")
                                    
                                    # 检查重试次数
                                    if msg_info['retries'] < self.max_ack_retries:
                                        # 增加重试次数并重新发送消息
                                        msg_info['retries'] += 1
                                        msg_info['send_time'] = current_time
                                        self.logger.info(f"Retrying Keep-Alive message (attempt {msg_info['retries']}/{self.max_ack_retries}): SeqID=0x{seq_id:04x}")
                                        
                                        # 4. 重试期间暂停所有主动推送
                                        self.logger.info("Pausing all active message pushes during Keep-Alive retry period")
                                        
                                        # 重新发送消息到所有活跃连接
                                        try:
                                            with self.connection_lock:
                                                for conn in self.connections:
                                                    try:
                                                        conn.sendall(msg_info['message'])
                                                        self.logger.log_las(f"Retried Keep-Alive message sent: SeqID=0x{seq_id:04x}")
                                                    except Exception as e:
                                                        self.logger.error(f"Error resending Keep-Alive message: {str(e)}")
                                        except Exception as e:
                                            self.logger.error(f"Error in connection lock: {str(e)}")
                                    else:
                                        # 达到最大重试次数，判定链路永久失效
                                        self.logger.error(f"Max Keep-Alive retries reached: SeqID=0x{seq_id:04x}, link permanently failed")
                                        del self.pending_messages[seq_id]
                                        
                                        # 1) 无视 TCP 表面连通状态，直接判定链路永久失效
                                        self.logger.info("Link permanently failed, initiating disconnect-reset-restart sequence")
                                        self._disconnect_reset_and_restart(reason="Keep-Alive failure")
                                        self.logger.info("Keep-Alive failure handling completed. Waiting for LAS to reconnect.")
                                else:
                                    # 非Keep-Alive消息的常规处理
                                    # 检查重试次数
                                    if msg_info['retries'] < self.max_ack_retries:
                                        # 增加重试次数并重新发送消息
                                        msg_info['retries'] += 1
                                        msg_info['send_time'] = current_time
                                        self.logger.info(f"Retrying message (attempt {msg_info['retries']}/{self.max_ack_retries}): SeqID=0x{seq_id:04x}")
                                        
                                        # 重新发送消息到所有活跃连接
                                        try:
                                            with self.connection_lock:
                                                for conn in self.connections:
                                                    try:
                                                        conn.sendall(msg_info['message'])
                                                        self.logger.log_las(f"Retried message sent: SeqID=0x{seq_id:04x}")
                                                    except Exception as e:
                                                        self.logger.error(f"Error resending message: {str(e)}")
                                        except Exception as e:
                                            self.logger.error(f"Error in connection lock: {str(e)}")
                                    else:
                                        # 达到最大重试次数，判定握手失败
                                        self.logger.error(f"Max retries reached for message: SeqID=0x{seq_id:04x}, handshake failed")
                                        del self.pending_messages[seq_id]
                                        
                                        # 1. 判定握手失败，主动断连并重置通信状态
                                        self.logger.info("Handshake failed, initiating disconnect-reset-restart sequence")
                                        self._disconnect_reset_and_restart(reason="handshake failure")
                                        self.logger.info("Handshake failure handling completed. Waiting for LAS to reconnect and initiate handshake.")
                    
                    # 检查连接无活动超时
                    # 注意：Keep-Alive消息由_keep_alive_loop线程统一处理，这里只记录日志
                    try:
                        if self.conversation_status == self.CONVERSATION_STATUS_CONNECTED:
                            time_since_last_msg = current_time - self.last_message_time
                            if time_since_last_msg > self.keep_alive_inactivity_timeout * 3:  # 3倍无活动超时时间
                                self.logger.warning(f"Connection inactive for {time_since_last_msg:.1f} seconds, Keep-Alive will be handled by _keep_alive_loop")
                                # 不再在这里发送Keep-Alive，由_keep_alive_loop线程统一处理
                    except Exception as e:
                        self.logger.error(f"Error checking connection inactivity: {str(e)}")
                    
                    # 检查握手超时 - LAS连接后未发送handshake消息
                    try:
                        with self.connection_lock:
                            expired_connections = []
                            for conn_id, state in list(self.connection_states.items()):
                                # 只检查已连接但未收到handshake消息的连接
                                if state['status'] == 'connected':
                                    time_since_connection = current_time - state['created_time']
                                    if time_since_connection > self.handshake_timeout:
                                        expired_connections.append(conn_id)
                            
                            # 处理握手超时的连接
                            for conn_id in expired_connections:
                                if conn_id in self.connection_states:
                                    state = self.connection_states[conn_id]
                                    addr = state['addr']
                                    time_since_connection = current_time - state['created_time']
                                    
                                    # 记录超时事件的详细信息
                                    self.logger.error(f"Handshake timeout detected for connection {conn_id} from {addr[0]}:{addr[1]}")
                                    self.logger.error(f"Timeout details: Connection time={time.ctime(state['created_time'])}, "
                                                    f"Elapsed time={time_since_connection:.1f} seconds, "
                                                    f"Timeout threshold={self.handshake_timeout} seconds")
                                    
                                    # 主动断开连接
                                    try:
                                        state['conn'].close()
                                        self.logger.info(f"Disconnected LAS connection {conn_id} due to handshake timeout")
                                    except Exception as e:
                                        self.logger.error(f"Error closing connection {conn_id}: {str(e)}")
                                    
                                    # 从连接列表和状态中移除
                                    if state['conn'] in self.connections:
                                        self.connections.remove(state['conn'])
                                    del self.connection_states[conn_id]
                                    
                                    # 生成符合系统日志管理规范的日志信息
                                    self.logger.log_las(f"Handshake timeout: ConnectionID={conn_id}, "
                                                      f"Address={addr[0]}:{addr[1]}, "
                                                      f"ErrorType=HandshakeTimeout")
                    except Exception as e:
                        self.logger.error(f"Error checking handshake timeout: {str(e)}")
                    
                    # 检查初始化序列超时 - 握手后30秒内未完成初始化
                    try:
                        if self.conversation_status == self.CONVERSATION_STATUS_INITIALIZATION and hasattr(self, 'initialization_start_time'):
                            time_since_initialization = current_time - self.initialization_start_time
                            if time_since_initialization > self.initialization_complete_timeout:
                                # 检查初始化是否完成
                                is_initialized = (
                                    len(self.initialized_requests['clear_queue']) >= 2 and
                                    len(self.initialized_requests['transfer_status']) >= 2 and
                                    self.initialized_requests['instrument_health'] and
                                    self.initialized_requests['test_inventory'] and
                                    self.initialized_requests['onboard_sample_info'] and
                                    self.initialized_requests['consumable_inventory']
                                )
                                
                                if not is_initialized:
                                    # 初始化序列超时
                                    self.logger.error(f"Initialization sequence timeout detected")
                                    self.logger.error(f"Timeout details: Initialization start time={time.ctime(self.initialization_start_time)}, "
                                                    f"Elapsed time={time_since_initialization:.1f} seconds, "
                                                    f"Timeout threshold={self.initialization_complete_timeout} seconds")
                                    
                                    # 记录未完成的初始化请求
                                    missing_requests = []
                                    if len(self.initialized_requests['clear_queue']) < 2:
                                        missing_requests.append(f"clear_queue (need 2, got {len(self.initialized_requests['clear_queue'])})")
                                    if len(self.initialized_requests['transfer_status']) < 2:
                                        missing_requests.append(f"transfer_status (need 2, got {len(self.initialized_requests['transfer_status'])})")
                                    if not self.initialized_requests['instrument_health']:
                                        missing_requests.append("instrument_health")
                                    if not self.initialized_requests['test_inventory']:
                                        missing_requests.append("test_inventory")
                                    if not self.initialized_requests['onboard_sample_info']:
                                        missing_requests.append("onboard_sample_info")
                                    if not self.initialized_requests['consumable_inventory']:
                                        missing_requests.append("consumable_inventory")
                                    
                                    self.logger.error(f"Missing initialization requests: {', '.join(missing_requests)}")
                                    
                                    # 1. 主动断连，全量重置通信层状态，重启监听
                                    self.logger.info("Initialization sequence timeout, initiating disconnect-reset-restart sequence")
                                    # 额外重置消息序列号计数器（初始化超时特有）
                                    with self.sequence_lock:
                                        self.sequence_id = 1
                                    self._disconnect_reset_and_restart(reason="initialization sequence timeout")
                                    self.logger.info("Initialization sequence timeout handling completed. Waiting for LAS to reconnect.")
                    except Exception as e:
                        self.logger.error(f"Error checking initialization sequence timeout: {str(e)}")
                except Exception as e:
                    if self.is_running:
                        self.logger.error(f"Error in timeout check: {str(e)}")
                    time.sleep(1)
        except Exception as e:
            self.logger.error(f"Critical error in timeout check thread: {str(e)}")
    
    def _handle_connection_reset(self):
        """处理连接重置逻辑"""
        if self.reset_in_progress:
            return
        
        self.reset_in_progress = True
        try:
            self.logger.info("Initiating connection reset due to communication failure")
            
            self._clear_pending_messages()
            self._reset_conversation_state()
            
            # 记录重置时间
            self.connection_reset_time = time.time()
            
            self.logger.info("Connection reset completed")
            
        except Exception as e:
            self.logger.error(f"Error handling connection reset: {str(e)}")
        finally:
            self.reset_in_progress = False
