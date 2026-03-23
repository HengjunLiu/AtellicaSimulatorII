#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试LAS原始数据日志格式
"""

import unittest
from unittest.mock import MagicMock
import tempfile
import os
import shutil
from logger.logger import Logger


class TestLASRawLogFormat(unittest.TestCase):
    """测试LAS原始数据日志格式"""
    
    def setUp(self):
        """设置测试环境"""
        # 创建临时日志目录
        self.temp_log_dir = tempfile.mkdtemp()
        
        # 创建模拟配置管理器
        self.mock_config_manager = MagicMock()
        self.mock_config_manager.get_logger_config.return_value = {
            'log_dir': self.temp_log_dir,
            'level': 'INFO',
            'console_output': False,
            'file_output': True,
            'backup_count': 7
        }
        
        # 创建日志管理器实例
        self.logger = Logger(self.mock_config_manager)
    
    def tearDown(self):
        """清理测试环境"""
        # 关闭所有日志处理器
        for logger in [self.logger.logger, self.logger.las_logger, self.logger.lis_logger, self.logger.las_raw_logger]:
            for handler in logger.handlers[:]:
                handler.close()
                logger.removeHandler(handler)
        
        # 删除临时日志目录
        shutil.rmtree(self.temp_log_dir)
    
    def test_log_las_raw_format(self):
        """测试LAS原始数据日志格式"""
        # 测试数据
        test_data = "020016000a000a00000000019bdb47d1f2ff00414303"
        
        # 测试1: 基本日志记录（无extra_info）
        self.logger.log_las_raw('SENT', test_data)
        
        # 测试2: 带extra_info的日志记录
        extra_info = {
            'sequence_id': 123,
            'message_type': 'ACK',
            'interface_position': 0,
            'carrier_occupancy': 1,
            'sample_id': 'SAMPLE001',
            'tests': ['TEST01', 'TEST02'],
            'metadata': {'source': 'LASModule', 'version': '1.0'}
        }
        self.logger.log_las_raw('RECEIVED', test_data, extra_info)
        
        # 获取日志文件路径 - LAS raw data logger使用自定义日期格式：las-rawdataYYYYMMDD.log
        import datetime
        today = datetime.datetime.now().strftime('%Y%m%d')
        log_file_path = os.path.join(self.temp_log_dir, f'las-rawdata{today}.log')
        
        # 检查日志文件是否存在
        self.assertTrue(os.path.exists(log_file_path), f"日志文件不存在: {log_file_path}")
        
        # 读取日志文件内容
        with open(log_file_path, 'r') as f:
            log_content = f.read()
        
        # 检查日志格式
        # 日志格式应该是: [S/R]:时间戳	[消息类型]	原始数据
        lines = log_content.strip().split('\n')
        self.assertEqual(len(lines), 2, f"日志文件应该有2行，实际有{len(lines)}行")
        
        for i, line in enumerate(lines):
            # 检查行是否以[S]或[R]开头
            self.assertRegex(line, r'^\[(S|R)\]:', f"日志行应该以'[S]:'或'[R]:'开头，实际是: {line}")
            
            # 检查行是否包含消息类型和描述
            self.assertRegex(line, r'\[0x[0-9A-F]{4}-[^\]]+\]', f"日志行应该包含消息类型和描述，实际是: {line}")
            
            # 将原始数据转换为格式化数据，用于验证
            formatted_test_data = ' '.join(test_data[i:i+2] for i in range(0, len(test_data), 2))
            
            # 检查行是否包含格式化数据
            self.assertIn(formatted_test_data, line, f"日志行应该包含格式化数据'{formatted_test_data}'，实际是: {line}")
            
            # 测试2的行应该包含extra_info
            if i == 1:  # 第二行是带extra_info的RECEIVED消息
                # 检查是否包含extra_info格式（包含key=value对）
                self.assertRegex(line, r'\t\[[^\]]*=.*?\]\t', f"日志行应该包含extra_info，实际是: {line}")
                # 检查是否包含特定的extra_info内容
                self.assertIn('sequence_id=123', line, f"日志行应该包含'sequence_id=123'，实际是: {line}")
                self.assertIn('sample_id=SAMPLE001', line, f"日志行应该包含'sample_id=SAMPLE001'，实际是: {line}")
                self.assertIn('tests=list(2)', line, f"日志行应该包含'tests=list(2)'，实际是: {line}")
                self.assertIn('metadata=dict(2)', line, f"日志行应该包含'metadata=dict(2)'，实际是: {line}")
            else:  # 第一行是无extra_info的SENT消息
                # 检查是否不包含extra_info
                self.assertNotRegex(line, r'\t\[[^\]]*=.*?\]\t', f"日志行不应该包含extra_info，实际是: {line}")
        
        print("日志格式测试通过!")
        print("日志内容:")
        print(log_content)


if __name__ == '__main__':
    unittest.main()