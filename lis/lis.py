#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LIS模块 - ASTM协议客户端实现
"""

import threading
import time
import random

from lis.protocol_mixin import ASTMProtocolMixin
from lis.connection_mixin import ConnectionMixin


class LISClient(ASTMProtocolMixin, ConnectionMixin):
    """LIS客户端，实现ASTM协议"""

    def __init__(self, config_manager, logger, core):
        """初始化LIS客户端

        Args:
            config_manager: 配置管理器实例
            logger: 日志管理器实例
            core: 核心模拟逻辑实例
        """
        self.config_manager = config_manager
        self.logger = logger
        self.core = core

        # 配置信息
        self.config = config_manager.get_lis_config()
        self.host = self.config.get('host', '127.0.0.1')
        self.port = self.config.get('port', 5000)
        self.result_delay = self.config.get('result_delay', 1800)  # 30分钟，单位秒
        self.reconnect_interval = self.config.get(
            'reconnect_interval', 30)  # 重连间隔，单位秒

        # 客户端状态
        self.client_socket = None
        self.is_running = False
        self.is_connected = False
        self.receive_thread = None
        self.buffer = ''
        self.connection_lock = threading.Lock()
        # 状态管理
        self.state = 'idle'  # 状态：idle（空闲）, sending（发送）, receiving（接收）
        self.last_activity_time = time.time()  # 最后一次操作的时间
        self.state_check_thread = None  # 状态检查线程
        # 记录发送的查询条码
        self.current_query_barcode = None
        # 错误回调函数，用于通知UI条码不一致等错误
        self.error_callback = None

        # 响应缓存，用于存储LIS服务器的响应
        self.response_cache = {}
        self.response_cache_lock = threading.Lock()

        # 待发送结果缓存，用于LIS未连接时缓存结果
        self.pending_results = []
        self.pending_results_lock = threading.Lock()

        # ASTM协议常量
        self.RECORD_SEP = '\x0d'  # 记录分隔符（CR）
        self.FIELD_SEP = '|'       # 字段分隔符
        self.COMPONENT_SEP = '^'   # 组件分隔符
        self.REPEAT_SEP = '~'      # 重复分隔符
        self.ESCAPE_SEP = '\\'     # 转义分隔符

        # 记录类型常量
        self.RECORD_TYPE_HEADER = 'H'
        self.RECORD_TYPE_PATIENT = 'P'
        self.RECORD_TYPE_ORDER = 'O'
        self.RECORD_TYPE_RESULT = 'R'
        self.RECORD_TYPE_COMMENT = 'C'
        self.RECORD_TYPE_TERMINATOR = 'L'

        self.logger.info(
            f"LISClient initialized, will connect to {self.host}:{self.port}")

    # ==================== 业务逻辑 ====================

    def _receive_sample(self, sample_id, tests, patient_info):
        """接收样本

        Args:
            sample_id: 样本ID
            tests: 测试项目列表
            patient_info: 患者信息
        """
        try:
            # 调用核心模块接收样本
            success = self.core.receive_sample(sample_id, tests, patient_info)

            if success:
                self.logger.info(
                    f"Sample {sample_id} received from LIS with tests {tests}")
                self.logger.log_lis(
                    f"Sample received: {sample_id}, Tests: {tests}")
            else:
                self.logger.error(f"Failed to receive sample {sample_id} from LIS - sample may already exist or no valid tests")
                self.logger.log_lis(f"Failed to receive sample: {sample_id} (already exists or invalid tests)")
        except Exception as e:
            self.logger.error(f"Exception receiving sample {sample_id}: {str(e)}")
            self.logger.log_lis(f"Exception receiving sample {sample_id}: {str(e)}")
            import traceback
            self.logger.error(f"Traceback: {traceback.format_exc()}")

    def _send_pending_results(self):
        """发送缓存的结果到LIS服务器"""
        with self.pending_results_lock:
            if not self.pending_results:
                return

            # 复制缓存列表并清空原列表
            results_to_send = self.pending_results.copy()
            self.pending_results = []

        self.logger.info(
            f"Sending {len(results_to_send)} pending results to LIS")
        self.logger.log_lis(
            f"Sending {len(results_to_send)} pending results to LIS")

        # 发送每个缓存的结果
        for result_info in results_to_send:
            try:
                sample_id = result_info['sample_id']
                result_msg = result_info['result_msg']

                self._send_message(result_msg)
                self.logger.info(
                    f"Pending result for sample {sample_id} sent successfully")
                self.logger.log_lis(
                    f"Pending result for sample {sample_id} sent successfully")

                # 添加短暂延迟，避免发送过快
                time.sleep(0.5)
            except Exception as e:
                self.logger.error(
                    f"Error sending pending result for sample {result_info.get('sample_id', 'unknown')}: {str(e)}")
                self.logger.log_lis(f"Error sending pending result: {str(e)}")

    # ==================== 公共API ====================

    def get_apply(self, barcode):
        """获取申请项目
        Args:
            barcode: 样本条码
        Returns:
            list: 申请项目列表
        """
        if not barcode:
            return []

        # 记录获取申请项目请求
        self.logger.log_lis(f"Getting apply for barcode: {barcode}")

        # 先检查缓存中是否有当前条码的数据
        with self.response_cache_lock:
            if barcode in self.response_cache:
                # 从缓存中获取结果
                test_orders = self.response_cache[barcode]
                # 从缓存中移除，避免重复使用
                del self.response_cache[barcode]
                self.logger.log_lis(
                    f"Retrieved apply from cache for barcode: {barcode}")
                # 转换为显示格式
                return [f"{test} - {self._get_test_name(test)}" for test in test_orders]

        # 清空响应缓存中的内容
        with self.response_cache_lock:
            if self.response_cache:
                self.logger.log_lis(
                    f"Clearing response cache before getting apply, current cache size: {len(self.response_cache)}")
                self.response_cache.clear()

        # 检查是否已连接到LIS服务器
        if not self.is_connected:
            self.logger.warning("Not connected to LIS server")
            return []

        try:
            # 发送查询消息到LIS服务器（传入barcode以便在发送过程中构建查询消息）
            self._send_message(barcode)

            # 等待并接收响应（添加简单的等待机制）
            self.logger.log_lis(
                f"Sent query for barcode: {barcode}, waiting for response...")

            # 等待响应，最多等待5秒
            start_time = time.time()
            while time.time() - start_time < 5:
                with self.response_cache_lock:
                    if barcode in self.response_cache:
                        # 从缓存中获取结果
                        test_orders = self.response_cache[barcode]
                        # 从缓存中移除，避免重复使用
                        del self.response_cache[barcode]
                        self.logger.log_lis(
                            f"Retrieved apply from cache for barcode: {barcode}")
                        # 转换为显示格式
                        return [f"{test} - {self._get_test_name(test)}" for test in test_orders]
                # 短暂延迟，避免CPU占用过高
                time.sleep(0.1)

            # 超时，返回空列表
            self.logger.warning(
                f"Timeout waiting for apply response for barcode: {barcode}")
            return []
        except Exception as e:
            self.logger.error(f"Error getting apply from LIS server: {str(e)}")
            return []

    def set_error_callback(self, callback):
        """设置错误回调函数

        Args:
            callback: 错误回调函数，接收错误信息作为参数
        """
        self.error_callback = callback

    def send_result(self, barcode, test_items):
        """发送结果到LIS服务器

        Args:
            barcode: 样本条码
            test_items: 项目列表，每个项目格式为 "测试代码 - 测试名称" 或 "测试代码"

        Returns:
            tuple: (success, message) 成功状态和消息
        """
        if not barcode:
            return False, "请输入条码"

        if not test_items:
            return False, "请输入测试项目"

        # 解析测试项目并生成随机结果
        results = {}
        for item in test_items:
            item = item.strip()
            if item and not item.startswith('错误:'):
                # 提取测试代码（假设格式为 "测试代码 - 测试名称"）
                if ' - ' in item:
                    test_code = item.split(' - ')[0]
                else:
                    test_code = item
                # 为每个测试项目生成随机结果
                results[test_code] = {
                    'value': round(random.uniform(10, 100), 2),
                    'unit': '',
                    'flags': '',
                    'status': 'completed',
                    'timestamp': time.time()
                }

        if not results:
            return False, "未找到测试项目"

        # 构建样本信息
        sample_info = {
            'sample_id': barcode,
            'results': results,
            'patient_info': {}
        }

        # 构建ASTM结果消息
        result_message = self._build_result_message(sample_info)

        # 检查LIS连接状态
        if not self.is_connected:
            # LIS未连接，缓存结果到pending_results
            with self.pending_results_lock:
                self.pending_results.append({
                    'sample_id': barcode,
                    'result_msg': result_message
                })
            self.logger.warning(f"LIS未连接，结果已缓存: {barcode}")
            self.logger.log_lis(f"LIS未连接，结果已缓存: {barcode}")
            return False, "LIS服务器未连接，结果已缓存"

        # 检查LIS客户端状态
        if self.state != 'idle':
            # LIS状态不为idle，缓存结果到pending_results
            with self.pending_results_lock:
                self.pending_results.append({
                    'sample_id': barcode,
                    'result_msg': result_message
                })
            self.logger.warning(f"LIS状态为{self.state}，结果已缓存: {barcode}")
            self.logger.log_lis(f"LIS状态为{self.state}，结果已缓存: {barcode}")
            return False, f"LIS客户端当前状态为 {self.state}，结果已缓存"

        try:
            # 发送结果到LIS服务器
            self._send_message(result_message)

            # 构建结果数据字符串用于日志
            result_data = f"条码: {barcode}\n"
            for test_code, result in results.items():
                result_data += f"{test_code}: {result['value']}\n"

            # 记录发送结果
            self.logger.log_lis(f"发送LIS结果: {result_data}")
            self.logger.info(f"发送LIS结果: {result_data}")

            return True, "结果发送成功"
        except Exception as e:
            # 发送失败，缓存结果到pending_results
            with self.pending_results_lock:
                self.pending_results.append({
                    'sample_id': barcode,
                    'result_msg': result_message
                })
            # 记录发送失败
            error_msg = f"发送结果失败，已缓存: {str(e)}"
            self.logger.error(error_msg)
            self.logger.log_lis(error_msg)
            return False, error_msg

    def generate_results(self, apply_items, barcode):
        """生成测试结果

        Args:
            apply_items: 申请项目列表，每个项目格式为 "测试代码 - 测试名称" 或 "测试代码"
            barcode: 样本条码

        Returns:
            str: 生成的结果数据字符串，格式为：
                条码: 1234567890
                TEST1: 123.45
                TEST2: 678.90
        """
        if not apply_items:
            return ""

        # 解析测试项目
        test_items = []
        for item in apply_items:
            item = item.strip()
            if item and not item.startswith('错误:'):
                # 提取测试代码（假设格式为 "测试代码 - 测试名称"）
                if ' - ' in item:
                    test_code = item.split(' - ')[0]
                else:
                    test_code = item
                test_items.append(test_code)

        if not test_items:
            return ""

        # 为每个测试项目生成随机结果
        results = {}
        for test in test_items:
            results[test] = {
                'value': round(random.uniform(10, 100), 2),
                'status': 'completed',
                'timestamp': time.time(),
                'unit': '',
                'flags': ''
            }

        # 构建结果消息
        result_data = f"条码: {barcode}\n"
        for test, result in results.items():
            result_data += f"{test}: {result['value']}\n"

        return result_data
