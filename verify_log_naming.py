#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
验证日志文件命名标准
"""

import os
import tempfile
import shutil
from logger.logger import Logger
from unittest.mock import MagicMock

def test_all_log_files():
    """测试所有日志文件的命名和功能"""
    print("开始验证日志文件命名标准...\n")
    
    # 创建临时日志目录
    temp_log_dir = tempfile.mkdtemp()
    
    try:
        # 创建模拟配置管理器
        mock_config_manager = MagicMock()
        mock_config_manager.get_logger_config.return_value = {
            'log_dir': temp_log_dir,
            'level': 'INFO',
            'console_output': False,
            'file_output': True,
            'backup_count': 7
        }
        
        # 创建日志管理器实例
        logger = Logger(mock_config_manager)
        
        # 测试主日志
        logger.info("测试主日志 - atellica-simulator.log")
        
        # 测试LAS通信日志
        logger.log_las("测试LAS通信日志 - las-communication.log")
        
        # 测试LIS通信日志
        logger.log_lis("测试LIS通信日志 - lis-communication.log")
        
        # 测试LAS原始数据日志
        test_hex_data = "020016000a000a00000000019bdb47d1f2ff00414303"
        logger.log_las_raw('SENT', test_hex_data)
        
        # 等待异步日志处理
        import time
        time.sleep(1)
        
        # 检查所有预期的日志文件是否存在
        expected_files = [
            'atellica-simulator.log',
            'las-communication.log',
            'lis-communication.log'
        ]
        
        # 检查LAS raw data日志（带日期后缀）
        import datetime
        today = datetime.datetime.now().strftime('%Y%m%d')
        las_raw_file = f'las-rawdata{today}.log'
        expected_files.append(las_raw_file)
        
        print("检查日志文件创建情况：")
        print("-" * 60)
        
        all_files_created = True
        for expected_file in expected_files:
            file_path = os.path.join(temp_log_dir, expected_file)
            if os.path.exists(file_path):
                size = os.path.getsize(file_path)
                print(f"✓ {expected_file} - 已创建 ({size} bytes)")
                
                # 验证文件内容
                with open(file_path, 'r') as f:
                    content = f.read()
                    if content:
                        print(f"  内容：{content[:50]}...")
                    else:
                        print(f"  内容：空文件")
            else:
                print(f"✗ {expected_file} - 未创建")
                all_files_created = False
        
        print("-" * 60)
        
        # 列出所有实际创建的文件
        print("\n目录中实际创建的文件：")
        for file in os.listdir(temp_log_dir):
            file_path = os.path.join(temp_log_dir, file)
            if os.path.isfile(file_path):
                size = os.path.getsize(file_path)
                print(f"  {file} ({size} bytes)")
        
        print("\n" + "-" * 60)
        
        if all_files_created:
            print("✓ 所有预期的日志文件都已创建，命名符合标准！")
            return True
        else:
            print("✗ 部分日志文件未创建或命名不符合标准！")
            return False
            
    finally:
        # 关闭所有日志处理器
        for logger_instance in [logger.logger, logger.las_logger, logger.lis_logger, logger.las_raw_logger]:
            for handler in logger_instance.handlers[:]:
                handler.close()
                logger_instance.removeHandler(handler)
        
        # 删除临时日志目录
        shutil.rmtree(temp_log_dir)

if __name__ == "__main__":
    success = test_all_log_files()
    exit(0 if success else 1)
