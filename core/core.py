#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Core模块 - 核心模拟逻辑

AtellicaCore 通过 mixin 模式将功能分散到多个模块中：
- StatusMixin: 仪器状态管理（status_mixin.py）
- InventoryMixin: 测试项目和耗材库存管理（inventory_mixin.py）
- QueueMixin: 样本装载队列管理（queue_mixin.py）
- WorkflowMixin: 样本工作流处理（workflow_mixin.py）
"""

import threading
import time
import random
from collections import defaultdict
import datetime

from core.models import LockedCarrier, LoadUnloadResult
from core.constants import (
    RemoteControlStatus, LockOwnership,
    LoadUnloadCommandStatus, SampleProcessingStatus, CarrierOccupancy,
)
from core.repository import SampleRepository
from core.status_mixin import StatusMixin
from core.inventory_mixin import InventoryMixin
from core.queue_mixin import QueueMixin
from core.workflow_mixin import WorkflowMixin


class AtellicaCore(StatusMixin, InventoryMixin, QueueMixin, WorkflowMixin):
    """Atellica核心模拟逻辑"""
    
    def __init__(self, config_manager, logger):
        """初始化核心模拟逻辑
        
        Args:
            config_manager: 配置管理器实例
            logger: 日志管理器实例
        """
        self.config_manager = config_manager
        self.logger = logger
        self.lis_client = None  # LIS客户端实例，稍后设置
        
        # 设备状态
        self.automation_interface_status = config_manager.get_core_config().get('automation_interface_status', 1)
        self.instrument_process_status = config_manager.get_core_config().get('instrument_process_status', 1)
        self.lis_connection_status = config_manager.get_core_config().get('lis_connection_status', 1)
        self.interface_positions = config_manager.get_core_config().get('interface_positions', 2)
        self.remote_control_status = config_manager.get_core_config().get('remote_control_status', [4, 5])
        self.lock_ownership = config_manager.get_core_config().get('lock_ownership', [2, 2])
        self.processing_backlog = config_manager.get_core_config().get('processing_backlog', 0)
        self.sample_acquisition_delay = config_manager.get_core_config().get('sample_acquisition_delay', 0)
        self.on_board_tube_count = config_manager.get_core_config().get('on_board_tube_count', 0)
        self.completed_tube_count = config_manager.get_core_config().get('completed_tube_count', 0)
        
        # 测试项目 inventory
        self.test_inventory = config_manager.get_test_inventory_config().copy()
        
        # 耗材 inventory
        self.consumable_inventory = config_manager.get_consumable_inventory_config().copy()
        
        # 样本管理
        self.samples = {}
        self.pending_results = {}
        
        # 队列管理
        self.queues = {
            0: [],  # IP0队列
            1: []   # IP1队列
        }
        self.locked_carriers = {
            0: None,  # IP0锁定的carrier
            1: None   # IP1锁定的carrier
        }
        self.ready_to_load = {
            0: False,  # IP0是否就绪装载（初始为False，与真实ATS一致）
            1: False   # IP1是否就绪装载（初始为False，与真实ATS一致）
        }
        self.return_ready_count = 0
        
        # 线程锁
        self.status_lock = threading.Lock()
        self.sample_lock = threading.Lock()
        self.inventory_lock = threading.Lock()
        
        # 样本工作流队列 - 用于优化线程使用
        self.sample_workflow_queue = []
        self.sample_workflow_lock = threading.Lock()
        self.sample_workflow_event = threading.Event()
        
        # 样本工作流处理线程 - 单个线程处理所有样本的工作流
        self.sample_workflow_thread = threading.Thread(target=self._process_sample_workflow_loop, daemon=True)
        self.sample_workflow_thread.start()
        
        # 样本工作流定时器管理 - 避免使用time.sleep阻塞线程
        self.sample_timers = {}
        self.sample_timers_lock = threading.Lock()
        
        # 结果生成线程
        self.result_thread = threading.Thread(target=self._generate_results_loop, daemon=True)
        self.result_thread.start()
        
        # 初始化数据库仓库
        self.repo = SampleRepository('data', self.logger)
        
        # 从数据库初始化样本数据
        self._initialize_from_database()
        
        self.logger.info("AtellicaCore initialized successfully")
    
    def _initialize_from_database(self):
        """从数据库初始化样本数据
        
        应用启动时，通过 Repository 查询数据，初始化样本数据和相关变量
        """
        try:
            self.logger.info("开始从数据库初始化样本数据...")
            
            # 加载在线样本
            records = self.repo.load_all_samples()
            
            if records:
                self.logger.info(f"发现 {len(records)} 条样本记录")
                
                for record in records:
                    sample_id = record[0]
                    load_time = record[1]
                    
                    try:
                        if isinstance(load_time, str):
                            load_time_obj = datetime.datetime.strptime(load_time, '%Y-%m-%d %H:%M:%S')
                            load_time_timestamp = load_time_obj.timestamp()
                        else:
                            load_time_timestamp = load_time
                    except Exception as e:
                        self.logger.warning(f"解析load_time失败: {e}，使用当前时间")
                        load_time_timestamp = time.time()
                    
                    self.samples[sample_id] = {
                        'sample_id': sample_id,
                        'status': 'completed',
                        'ready_for_unload': True,
                        'load_time': load_time_timestamp,
                        'timestamp': load_time_timestamp
                    }
                
                total_records = len(records)
                self.on_board_tube_count = total_records
                self.completed_tube_count = total_records
                self.return_ready_count = total_records
                
                self.logger.info(f"初始化完成: on_board_tube_count={self.on_board_tube_count}, completed_tube_count={self.completed_tube_count}, return_ready_count={self.return_ready_count}")
            else:
                self.logger.info("on_board_samples表中无记录")
                self.on_board_tube_count = 0
                self.completed_tube_count = 0
            
            # 初始化 lock_ownership
            self.logger.info("开始初始化lock_ownership...")
            
            try:
                locked_positions = self.repo.load_locked_carriers()
                
                interface_count = self.interface_positions
                new_lock_ownership = []
                
                for i in range(interface_count):
                    if i in locked_positions:
                        new_lock_ownership.append(1)
                    else:
                        new_lock_ownership.append(2)
                
                self.lock_ownership = new_lock_ownership
                self.logger.info(f"初始化lock_ownership完成: {self.lock_ownership}")
                
            except Exception as e:
                self.logger.warning(f"初始化lock_ownership失败: {e}，使用默认值")
            
            self.logger.info("从数据库初始化样本数据完成")
            
        except Exception as e:
            self.logger.error(f"初始化过程中的意外错误: {str(e)}")
            self.on_board_tube_count = 0
            self.completed_tube_count = 0
    
    def set_lis_client(self, lis_client):
        """设置LIS客户端实例
        
        Args:
            lis_client: LISClient实例
        """
        self.lis_client = lis_client
        self.logger.info("LIS client instance set in core")
    
    def set_las_server(self, las_server):
        """设置LAS服务器实例
        
        Args:
            las_server: LASServer实例
        """
        self.las_server = las_server
        self.logger.info("LAS server instance set in core")
    
    def _generate_results_loop(self):
        """结果生成循环，定期检查并生成样本结果"""
        while True:
            time.sleep(60)  # 每分钟检查一次
            current_time = time.time()
            
            with self.sample_lock:
                # 检查所有待生成结果的样本
                samples_to_process = []
                for sample_id, result_info in self.pending_results.items():
                    if current_time >= result_info['result_time']:
                        samples_to_process.append(sample_id)
                
                # 生成结果
                for sample_id in samples_to_process:
                    self._generate_sample_result(sample_id)
    
    def _generate_sample_result(self, sample_id):
        """生成样本结果
        
        Args:
            sample_id: 样本ID
        """
        with self.sample_lock:
            if sample_id not in self.pending_results:
                return
            
            sample_info = self.pending_results.pop(sample_id)
            sample = self.samples.get(sample_id)
            
            if not sample:
                return
            
        # 生成随机结果
        results = {}
        for test_code in sample['tests']:
            # 根据测试项目生成不同范围的随机结果
            if test_code.startswith('TEST'):
                # 模拟不同类型的测试结果
                if int(test_code[4:]) % 2 == 0:
                    # 整数结果
                    results[test_code] = {
                        'value': random.randint(10, 100),
                        'unit': 'mg/dL',
                        'flags': ''
                    }
                else:
                    # 小数结果
                    results[test_code] = {
                        'value': round(random.uniform(1.0, 10.0), 2),
                        'unit': 'mmol/L',
                        'flags': ''
                    }
            else:
                # 默认结果
                results[test_code] = {
                    'value': round(random.uniform(0.0, 100.0), 2),
                    'unit': 'U/L',
                    'flags': ''
                }
        
        # 更新样本状态
        with self.sample_lock:
            sample['status'] = 'completed'
            sample['results'] = results
            sample['completed_time'] = time.time()
            
            # 更新完成试管数量
            with self.status_lock:
                self.completed_tube_count += 1
        
        self.logger.info(f"Generated results for sample {sample_id}: {results}")
        
        # 通知LIS模块发送结果
        # 通过回调机制实现，由LIS模块注册回调函数
        if hasattr(self, 'result_callback') and callable(self.result_callback):
            try:
                self.result_callback(sample_id, results)
            except Exception as e:
                self.logger.error(f"Error calling result callback: {str(e)}")
    
    def register_result_callback(self, callback):
        """注册结果生成回调函数
        
        Args:
            callback: 回调函数，接受sample_id和results作为参数
        """
        self.result_callback = callback
    
    def receive_sample(self, sample_id, tests, patient_info=None):
        """接收样本
        
        Args:
            sample_id: 样本ID
            tests: 测试项目列表
            patient_info: 患者信息（可选）
            
        Returns:
            bool: 是否成功接收
        """
        self.logger.info(f"receive_sample called: sample_id={sample_id}, tests={tests}")
        
        with self.sample_lock:
            # 检查测试项目是否存在
            with self.inventory_lock:
                valid_tests = []
                self.logger.debug(f"Checking tests against inventory: {self.test_inventory.get('tests', [])}")
                for test_code in tests:
                    test_exists = any(test['name'] == test_code for test in self.test_inventory['tests'])
                    self.logger.debug(f"Test {test_code} exists: {test_exists}")
                    if test_exists:
                        valid_tests.append(test_code)
                    else:
                        self.logger.warning(f"Test {test_code} not found in inventory")
            
            if not valid_tests:
                self.logger.error(f"No valid tests for sample {sample_id}")
                return False
            
            if sample_id in self.samples:
                # 样本已存在，更新测试项目（LIS提供工作单）
                self.logger.info(f"Sample {sample_id} already exists, updating tests from LIS")
                self.samples[sample_id]['tests'] = valid_tests
                if patient_info:
                    # 确保patient_info键存在
                    if 'patient_info' not in self.samples[sample_id]:
                        self.samples[sample_id]['patient_info'] = {}
                    self.samples[sample_id]['patient_info'].update(patient_info)
                self.logger.info(f"Updated sample {sample_id} with tests {valid_tests} from LIS")
                
                # 如果样本已存在且工作流已完成或正在运行，调度结果生成步骤
                # 这处理LIS在UNLOAD后才响应的情况
                self.logger.info(f"Sample {sample_id}: LIS工单已更新，调度结果生成步骤")
                self._schedule_workflow_step(
                    sample_id,
                    'generate_results',
                    120,
                    lambda: self._workflow_step_generate_results(
                        sample_id, 
                        valid_tests, 
                        []
                    )
                )
                return True
            
            # 创建新样本记录
            sample = {
                'sample_id': sample_id,
                'tests': valid_tests,
                'patient_info': patient_info or {},
                'received_time': time.time(),
                'status': 'received',
                'results': None,
                'completed_time': None
            }
            
            self.samples[sample_id] = sample
            
            # 计算结果生成时间（5分钟后）
            result_delay = self.config_manager.get_lis_config().get('result_delay', 300)
            result_time = time.time() + result_delay
            
            self.pending_results[sample_id] = {
                'result_time': result_time,
                'sample_info': sample
            }
            
        self.logger.info(f"Received sample {sample_id} with tests {valid_tests}, results will be available at {time.ctime(result_time)}")
        return True
    
    def get_sample_info(self, sample_id):
        """获取样本信息
        
        Args:
            sample_id: 样本ID
            
        Returns:
            dict: 样本信息，不存在则返回None
        """
        with self.sample_lock:
            return self.samples.get(sample_id)
    
    def manual_eject_sample(self, sample_id):
        """手动弹出样本 - 标本已离开ATS，且不在LAS上
        
        Args:
            sample_id: 要弹出的样本ID
            
        Returns:
            bool: 是否成功弹出
        """
        with self.sample_lock:
            if sample_id not in self.samples:
                return False
            
            sample = self.samples[sample_id]
            
            # 检查样本状态
            if sample['status'] == 'unloaded':
                return False
            
            with self.status_lock:
                # 减少在管计数
                self.on_board_tube_count -= 1
                
                # 根据样本状态减少相应计数器
                if sample['statusII'] == 'completed':
                    self.completed_tube_count -= 1
                
                if sample.get('ready_for_unload', False):
                    self.return_ready_count -= 1
            
            # 从self.samples列表中移除样本
            del self.samples[sample_id]
            
            # 从数据库中删除样本记录
            self.repo.delete_sample(sample_id)
            
            return True
    
    def get_all_samples(self):
        """获取所有样本信息（从内存中的self.samples返回）

        Returns:
            dict: 所有样本信息
        """
        with self.sample_lock:
            return self.samples.copy()
    
    def _find_unloadable_sample(self, sample_id=None):
        """查找可卸载的样本
        
        优先检查指定的sample_id，若不符合条件则遍历查找第一个符合条件的样本。
        注意：此方法应在持有sample_lock的情况下调用。
        
        Args:
            sample_id: 可选的指定样本ID，优先检查
            
        Returns:
            str or None: 可卸载样本的ID，未找到则返回None
        """
        # 优先检查指定的sample_id
        if sample_id and sample_id in self.samples:
            sample = self.samples[sample_id]
            if sample['status'] == 'completed' and 'unloaded' not in sample and sample.get('ready_for_unload', False):
                return sample_id
        
        # 遍历查找第一个符合条件的样本
        for sid, sample in self.samples.items():
            if sample['status'] == 'completed' and 'unloaded' not in sample and sample.get('ready_for_unload', False):
                return sid
        
        return None
    
    def _perform_unload(self, target_sample_id, interface_position_index):
        """执行样本卸载操作
        
        注意：此方法应在持有sample_lock的情况下调用。
        
        Args:
            target_sample_id: 要卸载的样本ID
            interface_position_index: 接口位置索引
            
        Returns:
            tuple: (unload_result, sample_status)
        """
        sample = self.samples[target_sample_id]
        
        # 确定unload_result状态
        unload_result_status = self.get_load_unload_command_status(interface_position_index)
        
        # 标记样本为已卸载
        sample['unloaded'] = True
        sample_status = SampleProcessingStatus.PROCESSED_SUCCESSFULLY
        
        unload_result = LoadUnloadResult(sample_id=target_sample_id, status=unload_result_status)
        
        # 根据status执行相应操作
        if unload_result_status in [LoadUnloadCommandStatus.SUCCESS, LoadUnloadCommandStatus.ERROR_LOCK_CARRIER, LoadUnloadCommandStatus.ERROR_AUTOMATION_INTERFACE]:
            self.return_ready_count -= 1
            self.completed_tube_count -= 1
            self.on_board_tube_count -= 1
            
            # 从内存中删除样本信息
            if target_sample_id in self.samples:
                del self.samples[target_sample_id]
                self.logger.info(f"Sample {target_sample_id}: 已从内存中删除")
            
            # 从数据库中删除样本
            self.repo.delete_sample(target_sample_id)
            
            # 从IP1队列中删除样本（如果存在）
            self.remove_sample_from_queue(target_sample_id, interface_position_index=1)
        
        self.logger.info(f"Sample {target_sample_id}: 已成功UNLOAD")
        
        return unload_result, sample_status
    
    def process_load_unload(self, interface_position_index, carrier_occupancy, sample_id, tube_height, tube_diameter, elapsed_time):
        """处理装载/卸载请求
        
        Args:
            interface_position_index: 接口位置索引
            carrier_occupancy: carrier占用类型
            sample_id: 样本ID
            tube_height: 试管高度
            tube_diameter: 试管直径
            elapsed_time: 经过时间
            
        Returns:
            tuple: (load_result, unload_result, sample_status, onboard_count, completed_count, ready_to_load, return_ready_count)
        """
        with self.sample_lock:
            # 初始化结果
            load_result = None
            unload_result = None
            sample_status = SampleProcessingStatus.NO_TUBE_UNLOADED
            
            # 检查接口位置状态
            health_status = self.get_instrument_health()
            if interface_position_index >= health_status['interface_positions']:
                # 接口位置不存在
                load_result = LoadUnloadResult(sample_id='', status=LoadUnloadCommandStatus.INTERFACE_OFFLINE)
                return load_result, unload_result, sample_status, self.on_board_tube_count, self.completed_tube_count, self.get_ready_to_load(interface_position_index), self.return_ready_count
            
            # 检查远程控制状态
            remote_status = health_status['remote_control_status'][interface_position_index]
            
            # 处理Load操作
            if carrier_occupancy in [CarrierOccupancy.OCCUPIED, CarrierOccupancy.WITH_TUBE]:  # 有样本
                if remote_status in [RemoteControlStatus.LOADING_ONLY, RemoteControlStatus.EXCHANGE]:  # Loading Only or Exchange mode
                    # 执行装载操作
                    if self.locked_carriers[interface_position_index] is None:
                        # 锁定carrier
                        self.locked_carriers[interface_position_index] = LockedCarrier(
                            sample_id=sample_id,
                            carrier_occupancy=carrier_occupancy,
                        )
                        
                        # 持久化存储锁定状态到数据库
                        interface_positions = f"IP{interface_position_index}"
                        self.repo.save_locked_carrier(interface_positions, sample_id, carrier_occupancy)
                        
                        # 从队列中获取并删除第一项数据
                        queue_sample_id = None
                        try:
                            if self.queues.get(interface_position_index):
                                # 取出队列第一项数据
                                queue_item = self.queues[interface_position_index].pop(0)
                                queue_sample_id = queue_item.get('sample_id')
                        except (IndexError, KeyError, AttributeError) as e:
                            self.logger.error(f"Error processing queue: {e}")
                            queue_sample_id = None
                        
                        # 检查样本是否存在
                        if sample_id in self.samples:
                            sample = self.samples[sample_id]
                            if sample['status'] == 'received':
                                sample['status'] = 'processing'
                                sample_status = SampleProcessingStatus.PROCESSED_SUCCESSFULLY
                                
                                # 确定load_result['status']的值
                                load_result_status = self.get_load_unload_command_status(interface_position_index)
                                if queue_sample_id and queue_sample_id != sample_id:
                                    load_result_status = LoadUnloadCommandStatus.QUEUE_MISMATCH
                                
                                load_result = LoadUnloadResult(sample_id=sample_id, status=load_result_status)
                                
                                # 根据status执行相应操作
                                if load_result_status == LoadUnloadCommandStatus.SUCCESS:
                                    self.on_board_tube_count += 1
                                
                                # 将样本信息插入数据库
                                load_time = sample.get('load_time', time.time())
                                self.repo.insert_sample(sample_id, load_time)
                            else:
                                load_result = LoadUnloadResult(sample_id=sample_id, status=LoadUnloadCommandStatus.INSTRUMENT_SKIPPED)
                                
                                # 确保其他状态值也有处理逻辑
                                if load_result['status'] == LoadUnloadCommandStatus.INSTRUMENT_SKIPPED:
                                    self.logger.info(f"Instrument skipped loading for sample {sample_id}")
                        else:
                            # 样本不存在，创建新样本记录
                            current_time = time.time()
                            self.samples[sample_id] = {
                                'sample_id': sample_id,
                                'status': 'processing',
                                'tests': [],
                                'results': {},
                                'timestamp': current_time,
                                'load_time': current_time,
                                'interface_position': interface_position_index
                            }
                            
                            # 确定load_result['status']的值
                            load_result_status = self.get_load_unload_command_status(interface_position_index)
                            if queue_sample_id and queue_sample_id != sample_id:
                                load_result_status = LoadUnloadCommandStatus.QUEUE_MISMATCH
                            
                            load_result = LoadUnloadResult(sample_id=sample_id, status=load_result_status)
                            sample_status = SampleProcessingStatus.PROCESSED_SUCCESSFULLY
                            
                            # 根据status执行相应操作
                            if load_result_status == LoadUnloadCommandStatus.SUCCESS:
                                self.on_board_tube_count += 1
                            
                            # 将样本信息插入数据库
                            self.repo.insert_sample(sample_id, current_time)
                            
                            # 将样本添加到工作流队列（使用单个工作线程处理，避免创建大量线程）
                            self._add_sample_to_workflow_queue(sample_id)
                    else:
                        # carrier已被锁定
                        load_result = LoadUnloadResult(sample_id=sample_id, status=LoadUnloadCommandStatus.ERROR_LOCK_CARRIER)
                else:
                    # 远程控制状态不允许装载
                    load_result = LoadUnloadResult(sample_id=sample_id, status=LoadUnloadCommandStatus.SKIPPED)
            else:
                # 空carrier
                load_result = LoadUnloadResult(sample_id='', status=LoadUnloadCommandStatus.SUCCESS)
                
                # 处理Unload操作
                if remote_status in [RemoteControlStatus.UNLOADING_ONLY, RemoteControlStatus.EXCHANGE]:
                    # 执行卸载操作
                    if self.locked_carriers[interface_position_index] is None:
                        # 锁定carrier用于卸载
                        self.locked_carriers[interface_position_index] = LockedCarrier(
                            sample_id='',
                            carrier_occupancy=carrier_occupancy,
                        )
                        
                        # 持久化存储锁定状态到数据库
                        interface_positions = f"IP{interface_position_index}"
                        self.repo.save_locked_carrier(interface_positions, '', carrier_occupancy)
                        
                        # 检查是否有样本需要卸载到空carrier
                        if self.return_ready_count > 0:
                            target_sid = self._find_unloadable_sample(sample_id)
                            if target_sid:
                                unload_result, sample_status = self._perform_unload(target_sid, interface_position_index)
                        else:
                            # 没有样本需要卸载
                            unload_result = LoadUnloadResult(sample_id='', status=LoadUnloadCommandStatus.SKIPPED)
                    else:
                        # carrier已被锁定
                        unload_result = LoadUnloadResult(sample_id='', status=LoadUnloadCommandStatus.ERROR_LOCK_CARRIER)
                else:
                    # 远程控制状态不允许卸载
                    unload_result = LoadUnloadResult(sample_id='', status=LoadUnloadCommandStatus.SKIPPED)
            
            # 释放锁定的carrier
            if self.locked_carriers[interface_position_index] is not None:
                # 从数据库中删除锁定状态记录
                interface_positions = f"IP{interface_position_index}"
                self.repo.delete_locked_carrier(interface_positions)
                # 释放锁定
                self.locked_carriers[interface_position_index] = None
            
            # 在锁内部直接获取ready_to_load值，避免调用get_ready_to_load导致死锁
            ready_to_load_value = 1 if self.ready_to_load.get(interface_position_index, False) else 0
            
            return load_result, unload_result, sample_status, self.on_board_tube_count, self.completed_tube_count, ready_to_load_value, self.return_ready_count
