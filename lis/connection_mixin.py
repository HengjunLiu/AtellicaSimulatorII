#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LIS连接管理混入类 - TCP连接生命周期管理
"""

import socket
import threading
import time


class ConnectionMixin:
    """TCP连接生命周期管理：启动、停止、连接、接收、发送"""

    def start(self):
        """启动LIS客户端"""
        if self.is_running:
            self.logger.warning("LISClient is already running")
            return

        self.is_running = True
        self.logger.info("LISClient started")

        # 启动连接线程
        connect_thread = threading.Thread(
            target=self._connect_loop, daemon=True)
        connect_thread.start()

        # 启动状态检查线程
        self.state_check_thread = threading.Thread(
            target=self._state_check_loop, daemon=True)
        self.state_check_thread.start()

    def stop(self):
        """停止LIS客户端"""
        self.is_running = False

        try:
            # 关闭连接
            if self.client_socket:
                self.client_socket.close()
                self.client_socket = None

            self.is_connected = False
            self.logger.info("LISClient stopped")
        except Exception as e:
            self.logger.error(f"Error stopping LISClient: {str(e)}")

    def _connect_loop(self):
        """连接循环，负责维护与LIS服务器的连接"""
        while self.is_running:
            if not self.is_connected:
                self.logger.info(
                    f"Attempting to connect to LIS server at {self.host}:{self.port}...")
                self.logger.log_lis(
                    f"Attempting to connect to LIS server at {self.host}:{self.port}...")
                if self._connect():
                    self.logger.info(
                        f"Connected to LIS server at {self.host}:{self.port}")
                    self.logger.log_lis(
                        f"Connected to LIS server at {self.host}:{self.port}")
                    # 启动接收线程
                    self.receive_thread = threading.Thread(
                        target=self._receive_data, daemon=True)
                    self.receive_thread.start()
                else:
                    self.logger.error(
                        f"Failed to connect to LIS server. Retrying in {self.reconnect_interval} seconds...")
                    self.logger.log_lis(
                        f"Failed to connect to LIS server. Retrying in {self.reconnect_interval} seconds...")
                    time.sleep(self.reconnect_interval)
            time.sleep(1)

    def _connect(self):
        """连接到LIS服务器

        Returns:
            bool: 连接是否成功
        """
        try:
            self.client_socket = socket.socket(
                socket.AF_INET, socket.SOCK_STREAM)
            # 移除超时设置，避免因超时而断开连接
            # self.client_socket.settimeout(10)
            self.client_socket.connect((self.host, self.port))
            self.is_connected = True
            # 更新核心LIS连接状态为已连接
            self.core.update_lis_connection_status(1)  # 1: Connected
            # 记录连接成功到LIS通讯日志
            self.logger.log_lis(
                f"Connection established to {self.host}:{self.port}")

            # 发送缓存的结果
            self._send_pending_results()

            return True
        except Exception as e:
            self.logger.error(f"Connection error: {str(e)}")
            self.logger.log_lis(f"Connection error: {str(e)}")
            self.is_connected = False
            # 更新核心LIS连接状态为断开连接
            self.core.update_lis_connection_status(2)  # 2: Disconnected
            return False

    def _receive_data(self):
        """接收LIS服务器数据"""
        while self.is_running and self.is_connected:
            # 检查套接字是否有效
            if not self.client_socket:
                self.is_connected = False
                break

            try:
                # 设置一个较短的超时，以便能够定期检查连接状态
                self.client_socket.settimeout(5)  # 5秒超时
                # 接收数据
                data = self.client_socket.recv(4096)
                if not data:
                    self.logger.info("Connection to LIS server closed")
                    self.logger.log_lis("Connection to LIS server closed")
                    self.is_connected = False
                    # 更新核心LIS连接状态为断开连接
                    self.core.update_lis_connection_status(
                        2)  # 2: Disconnected
                    # 关闭套接字
                    if self.client_socket:
                        try:
                            self.client_socket.close()
                        except:
                            pass
                        self.client_socket = None
                    break

                # 更新最后操作时间
                self.last_activity_time = time.time()

                # 立即显示收到的数据到日志
                self.logger.log_lis(f"R: {repr(data)}")

                # 转换为字符串并添加到缓冲区
                data_str = data.decode('ascii', errors='replace')
                self.buffer += data_str

                # 检查是否包含EOT字符(0x04)
                if '\x04' in data_str:
                    # 收到EOT，不回消息
                    self.logger.log_lis("R: " + '\x04')
                    # 结束接收状态，进入空闲状态
                    if self.state == 'receiving':
                        self.state = 'idle'
                        self.logger.log_lis(
                            "Exited receiving state, entered idle state")
                    # 处理包含EOT的完整消息
                    self._process_buffer_with_eot()

                elif '\x05' in data_str:
                    # 收到ENQ，回ACK
                    self.logger.log_lis("R: ENQ")
                    # 进入接收状态
                    self.state = 'receiving'
                    self.logger.log_lis("Entered receiving state")
                    self._send_ack()
                else:
                    # 如果在接收状态，回复ACK
                    # 发送状态时不回复ACK，避免在发送EOT后又发送ACK
                    if self.state == 'receiving':
                        self._send_ack()

            except socket.timeout:
                # 超时异常，不断开连接，继续等待数据
                # 这是正常的，因为我们设置了超时以便定期检查连接状态
                continue
            except socket.error as e:
                error_msg = f"Error receiving data from LIS server: {str(e)}"
                # 只记录错误，不显示在日志中，避免干扰用户
                # self.logger.error(error_msg)
                # self.logger.log_lis(error_msg)
                self.is_connected = False
                # 更新核心LIS连接状态为断开连接
                self.core.update_lis_connection_status(2)  # 2: Disconnected
                # 关闭套接字
                if self.client_socket:
                    try:
                        self.client_socket.close()
                    except:
                        pass
                    self.client_socket = None
                break
            except Exception as e:
                error_msg = f"Unexpected error in LIS receive thread: {str(e)}"
                # 只记录错误，不显示在日志中，避免干扰用户
                # self.logger.error(error_msg)
                # self.logger.log_lis(error_msg)
                self.is_connected = False
                # 更新核心LIS连接状态为断开连接
                self.core.update_lis_connection_status(2)  # 2: Disconnected
                # 关闭套接字
                if self.client_socket:
                    try:
                        self.client_socket.close()
                    except:
                        pass
                    self.client_socket = None
                break

    def _state_check_loop(self):
        """状态检查循环，用于检查无操作时间并自动回到空闲状态"""
        while self.is_running:
            try:
                current_time = time.time()
                # 检查是否超过100秒无操作
                if current_time - self.last_activity_time > 100:
                    # 如果当前状态不是空闲，设置为空闲
                    if self.state != 'idle':
                        self.logger.log_lis(
                            f"Auto reset to idle state after 100s of inactivity")
                        self.state = 'idle'
                # 每10秒检查一次
                time.sleep(10)
            except Exception as e:
                self.logger.error(f"Error in state check loop: {str(e)}")
                time.sleep(10)

    def _send_message(self, message_or_barcode):
        """发送消息到LIS服务器

        Args:
            message_or_barcode: 要发送的ASTM消息或样本条码
        """
        # 更新最后操作时间
        self.last_activity_time = time.time()

        # 只在空闲状态时处理发送请求
        if self.state != 'idle':
            self.logger.log_lis(
                f"Cannot send message: current state is {self.state}, expected idle")
            return

        with self.connection_lock:
            if self.is_connected and self.client_socket:
                try:
                    # 确定要发送的消息
                    if '|' not in message_or_barcode or '\x0d' not in message_or_barcode:
                        # 如果传入的是条码，构建查询消息
                        barcode = message_or_barcode
                        self.logger.log_lis(
                            f"Building query message for barcode: {barcode}")
                        # 记录当前查询的条码
                        self.current_query_barcode = barcode
                        message = self._build_query_message(barcode)
                    else:
                        # 否则直接使用传入的消息
                        message = message_or_barcode

                    # 先发送ENQ字符(0x05)
                    enq_char = '\x05'
                    self.client_socket.sendall(enq_char.encode('ascii'))
                    self.logger.log_lis(f"S: ENQ")
                    # 进入发送状态
                    self.state = 'sending'
                    self.logger.log_lis("Entered sending state")
                    
                    # 发送实际的ASTM消息
                    self.logger.log_lis(
                        f"Preparing to send message, length: {len(message)} bytes")
                    self.logger.log_lis(
                        f"Message preview: {repr(message[:100])}...")  # 只显示前100个字符

                    encoded_message = message.encode('ascii')
                    # 一次性发送整个消息
                    self.client_socket.sendall(encoded_message)
                    self.logger.log_lis(f"S: {repr(message)}")
                    self.logger.log_lis(
                        f"S: Sent {len(encoded_message)} bytes at once")
                    self.logger.log_lis("Message sent successfully")

                    # 发送EOT
                    eot_char = '\x04'
                    self.client_socket.sendall(
                        eot_char.encode('ascii'))
                    self.logger.log_lis(f"S: EOT")
                    # 结束发送状态，进入空闲状态
                    self.state = 'idle'
                    self.logger.log_lis(
                        "Exited sending state, entered idle state")
                except Exception as e:
                    self.logger.error(
                        f"Error sending message to LIS server: {str(e)}")
                    # 尝试发送EOT，确保连接状态正确
                    try:
                        eot_char = '\x04'
                        self.client_socket.sendall(eot_char.encode('ascii'))
                        self.logger.log_lis(f"S: EOT (error recovery)")
                    except:
                        # 发送EOT失败，忽略错误
                        pass
                    # 结束发送状态，进入空闲状态
                    self.state = 'idle'
                    self.logger.log_lis(
                        "Exited sending state due to error, entered idle state")
                    self.is_connected = False
