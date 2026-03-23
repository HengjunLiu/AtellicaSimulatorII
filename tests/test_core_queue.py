#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AtellicaCore 队列功能单元测试
测试 remove_sample_from_queue 方法的正确性
"""

import unittest
import sys
import os
import time
from unittest.mock import MagicMock, patch

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import AtellicaCore


class TestRemoveSampleFromQueue(unittest.TestCase):
    """测试从队列中删除样本信息的功能"""

    def setUp(self):
        """设置测试环境"""
        # 创建模拟对象
        self.mock_config_manager = MagicMock()
        self.mock_logger = MagicMock()

        # 配置模拟对象
        self.mock_config_manager.get_lis_config.return_value = {
            'result_delay': 300,
            'auto_ack': True
        }
        self.mock_config_manager.get_instrument_config.return_value = {
            'serial_number': 'TEST123',
            'instrument_id': '0xFF'
        }

        # 创建 AtellicaCore 实例
        self.core = AtellicaCore(self.mock_config_manager, self.mock_logger)

    def tearDown(self):
        """清理测试环境"""
        pass

    def test_remove_sample_from_ip1_queue_success(self):
        """测试成功从IP1队列中删除样本"""
        # 准备测试数据
        sample_id = "TEST001"
        carrier_info = {
            'carrier_occupancy': 1,
            'sample_id': sample_id,
            'sample_priority': 1,
            'tube_height': 100,
            'tube_diameter': 16
        }

        # 将样本添加到IP1队列
        self.core.queues[1].append(carrier_info)
        self.assertEqual(len(self.core.queues[1]), 1)

        # 调用删除方法
        result = self.core.remove_sample_from_queue(sample_id, interface_position_index=1)

        # 验证结果
        self.assertTrue(result)
        self.assertEqual(len(self.core.queues[1]), 0)
        self.mock_logger.info.assert_called_with(f"Sample {sample_id}: 已从IP1队列中删除")

    def test_remove_sample_from_ip0_queue_success(self):
        """测试成功从IP0队列中删除样本"""
        # 准备测试数据
        sample_id = "TEST002"
        carrier_info = {
            'carrier_occupancy': 2,
            'sample_id': sample_id,
            'sample_priority': 2,
            'tube_height': 75,
            'tube_diameter': 13
        }

        # 将样本添加到IP0队列
        self.core.queues[0].append(carrier_info)
        self.assertEqual(len(self.core.queues[0]), 1)

        # 调用删除方法
        result = self.core.remove_sample_from_queue(sample_id, interface_position_index=0)

        # 验证结果
        self.assertTrue(result)
        self.assertEqual(len(self.core.queues[0]), 0)

    def test_remove_sample_from_all_queues(self):
        """测试从所有队列中搜索并删除样本"""
        # 准备测试数据
        sample_id = "TEST003"
        carrier_info = {
            'carrier_occupancy': 1,
            'sample_id': sample_id,
            'sample_priority': 1,
            'tube_height': 100,
            'tube_diameter': 16
        }

        # 将样本添加到IP1队列
        self.core.queues[1].append(carrier_info)

        # 调用删除方法（不指定interface_position_index）
        result = self.core.remove_sample_from_queue(sample_id)

        # 验证结果
        self.assertTrue(result)
        self.assertEqual(len(self.core.queues[1]), 0)
        self.mock_logger.info.assert_called_with(f"Sample {sample_id}: 已从IP1队列中删除")

    def test_remove_sample_not_found_in_specific_queue(self):
        """测试在指定队列中未找到样本的情况"""
        # 准备测试数据
        sample_id = "NOTFOUND001"

        # 调用删除方法（队列为空）
        result = self.core.remove_sample_from_queue(sample_id, interface_position_index=1)

        # 验证结果
        self.assertFalse(result)
        self.mock_logger.warning.assert_called_with(f"Sample {sample_id}: 在IP1队列中未找到")

    def test_remove_sample_not_found_in_all_queues(self):
        """测试在所有队列中都未找到样本的情况"""
        # 准备测试数据
        sample_id = "NOTFOUND002"

        # 调用删除方法（不指定interface_position_index）
        result = self.core.remove_sample_from_queue(sample_id)

        # 验证结果
        self.assertFalse(result)
        self.mock_logger.warning.assert_called_with(f"Sample {sample_id}: 在任何队列中都未找到")

    def test_remove_sample_from_nonexistent_queue(self):
        """测试从不存在的队列中删除样本的情况"""
        # 准备测试数据
        sample_id = "TEST004"

        # 调用删除方法（指定不存在的队列索引）
        result = self.core.remove_sample_from_queue(sample_id, interface_position_index=99)

        # 验证结果
        self.assertFalse(result)
        self.mock_logger.warning.assert_called_with("Queue IP99 does not exist")

    def test_remove_sample_with_exception(self):
        """测试删除过程中发生异常的情况"""
        # 模拟异常
        self.core.queues = None  # 这将导致遍历时发生异常

        # 调用删除方法
        result = self.core.remove_sample_from_queue("TEST005")

        # 验证结果
        self.assertFalse(result)
        self.mock_logger.error.assert_called()

    def test_remove_sample_multiple_samples_in_queue(self):
        """测试队列中有多个样本时删除特定样本"""
        # 准备测试数据
        sample_id_1 = "TEST006"
        sample_id_2 = "TEST007"

        carrier_info_1 = {
            'carrier_occupancy': 1,
            'sample_id': sample_id_1,
            'sample_priority': 1,
            'tube_height': 100,
            'tube_diameter': 16
        }

        carrier_info_2 = {
            'carrier_occupancy': 2,
            'sample_id': sample_id_2,
            'sample_priority': 2,
            'tube_height': 75,
            'tube_diameter': 13
        }

        # 将两个样本添加到IP1队列
        self.core.queues[1].append(carrier_info_1)
        self.core.queues[1].append(carrier_info_2)
        self.assertEqual(len(self.core.queues[1]), 2)

        # 删除第一个样本
        result = self.core.remove_sample_from_queue(sample_id_1, interface_position_index=1)

        # 验证结果
        self.assertTrue(result)
        self.assertEqual(len(self.core.queues[1]), 1)
        self.assertEqual(self.core.queues[1][0]['sample_id'], sample_id_2)

    def test_thread_safety(self):
        """测试线程安全性"""
        import threading

        # 准备测试数据
        sample_ids = [f"THREAD_TEST_{i}" for i in range(10)]

        for i, sample_id in enumerate(sample_ids):
            carrier_info = {
                'carrier_occupancy': 1,
                'sample_id': sample_id,
                'sample_priority': 1,
                'tube_height': 100,
                'tube_diameter': 16
            }
            self.core.queues[1].append(carrier_info)

        results = []

        def remove_sample(sample_id):
            result = self.core.remove_sample_from_queue(sample_id, interface_position_index=1)
            results.append(result)

        # 创建多个线程同时删除样本
        threads = []
        for sample_id in sample_ids:
            t = threading.Thread(target=remove_sample, args=(sample_id,))
            threads.append(t)

        # 启动所有线程
        for t in threads:
            t.start()

        # 等待所有线程完成
        for t in threads:
            t.join()

        # 验证结果
        self.assertEqual(len(results), 10)
        self.assertTrue(all(results))  # 所有删除操作都应该成功
        self.assertEqual(len(self.core.queues[1]), 0)  # 队列应该为空


if __name__ == '__main__':
    # 运行测试
    unittest.main(verbosity=2)
