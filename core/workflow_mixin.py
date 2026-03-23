#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
工作流处理混入类 - 样本工作流调度、LIS查询、结果生成、UNLOAD准备
"""

import threading
import time
import random


class WorkflowMixin:
    """样本工作流处理相关方法"""

    def _process_sample_workflow_loop(self):
        """样本工作流处理循环 - 单个线程处理所有样本的工作流
        
        从队列中获取样本ID，依次处理每个样本的工作流
        避免为每个样本创建单独的线程
        """
        self.logger.info("样本工作流处理线程已启动")
        
        while True:
            try:
                # 等待队列中有样本
                self.sample_workflow_event.wait(timeout=1.0)
                
                with self.sample_workflow_lock:
                    if not self.sample_workflow_queue:
                        self.sample_workflow_event.clear()
                        continue
                    # 获取队列中的第一个样本
                    sample_id = self.sample_workflow_queue.pop(0)
                
                # 处理样本工作流
                self.logger.info(f"工作流线程开始处理样本: {sample_id}")
                self._process_sample_workflow(sample_id)
                
            except Exception as e:
                self.logger.error(f"样本工作流处理循环出错: {str(e)}")
                import traceback
                self.logger.error(f"Traceback: {traceback.format_exc()}")
    
    def _add_sample_to_workflow_queue(self, sample_id):
        """将样本添加到工作流队列
        
        Args:
            sample_id: 样本ID
        """
        with self.sample_workflow_lock:
            # 检查样本是否已在队列中
            if sample_id not in self.sample_workflow_queue:
                self.sample_workflow_queue.append(sample_id)
                self.sample_workflow_event.set()
                self.logger.info(f"样本 {sample_id} 已添加到工作流队列，当前队列长度: {len(self.sample_workflow_queue)}")
            else:
                self.logger.warning(f"样本 {sample_id} 已在工作流队列中，跳过")
    
    def _schedule_workflow_step(self, sample_id, step_name, delay_seconds, step_func):
        """调度工作流步骤 - 使用定时器替代time.sleep
        
        Args:
            sample_id: 样本ID
            step_name: 步骤名称
            delay_seconds: 延迟秒数
            step_func: 步骤执行函数
        """
        # 检查是否已经存在该步骤的定时器（避免重复调度）
        with self.sample_timers_lock:
            if sample_id in self.sample_timers and step_name in self.sample_timers[sample_id]:
                self.logger.info(f"Sample {sample_id}: 工作流步骤 {step_name} 已经调度，跳过重复调度")
                return
        
        def timer_callback():
            try:
                # 清除定时器记录
                with self.sample_timers_lock:
                    if sample_id in self.sample_timers and step_name in self.sample_timers[sample_id]:
                        del self.sample_timers[sample_id][step_name]
                # 执行步骤
                step_func()
            except Exception as e:
                self.logger.error(f"Sample {sample_id}: 工作流步骤 {step_name} 执行出错: {str(e)}")
                import traceback
                self.logger.error(f"Traceback: {traceback.format_exc()}")
        
        # 创建定时器
        timer = threading.Timer(delay_seconds, timer_callback)
        timer.daemon = True
        
        # 记录定时器
        with self.sample_timers_lock:
            if sample_id not in self.sample_timers:
                self.sample_timers[sample_id] = {}
            self.sample_timers[sample_id][step_name] = timer
        
        # 启动定时器
        timer.start()
        self.logger.info(f"Sample {sample_id}: 已调度工作流步骤 {step_name}，延迟 {delay_seconds} 秒")
    
    def _cancel_sample_timers(self, sample_id):
        """取消样本的所有定时器
        
        Args:
            sample_id: 样本ID
        """
        with self.sample_timers_lock:
            if sample_id in self.sample_timers:
                for step_name, timer in self.sample_timers[sample_id].items():
                    timer.cancel()
                    self.logger.info(f"Sample {sample_id}: 已取消工作流步骤 {step_name} 的定时器")
                del self.sample_timers[sample_id]
    
    def _workflow_step_lis_query(self, sample_id):
        """工作流步骤1: 询问LIS工单
        
        Args:
            sample_id: 样本ID
        """
        try:
            self.logger.info(f"Sample {sample_id}: 开始执行LIS工单查询步骤")
            
            with self.sample_lock:
                if sample_id not in self.samples:
                    self.logger.warning(f"Sample {sample_id}: 样本不存在，跳过LIS查询")
                    return
                
                # 检查样本是否已经有测试项目（通过receive_sample获得）
                if 'tests' in self.samples[sample_id] and self.samples[sample_id]['tests']:
                    existing_tests = self.samples[sample_id]['tests']
                    self.logger.info(f"Sample {sample_id}: 样本已有测试项目 {existing_tests}，跳过LIS查询")
                    # 直接生成结果
                    self._schedule_workflow_step(
                        sample_id,
                        'generate_results',
                        120,
                        lambda: self._workflow_step_generate_results(
                            sample_id, 
                            existing_tests, 
                            []
                        )
                    )
                    return
                
                selected_tests = []
                lis_query_success = False
                
                # 检查是否有LIS客户端实例
                if hasattr(self, 'lis_client') and self.lis_client:
                    # 调用LIS客户端的query_worklist方法查询工单
                    self.logger.info(f"Sample {sample_id}: 使用真实ASTM协议询问LIS工单")
                    
                    # 调用get_apply方法获取测试订单
                    selected_tests = self.lis_client.get_apply(sample_id)
                    
                    if selected_tests:
                        self.logger.info(f"Sample {sample_id}: 收到LIS真实工单，测试项目: {selected_tests}")
                        lis_query_success = True
                    else:
                        self.logger.warning(f"Sample {sample_id}: 未收到LIS工单，等待LIS恢复后重试")
                        # LIS查询超时，不生成测试项目，稍后重试
                        self._schedule_workflow_step(
                            sample_id,
                            'lis_query_retry',
                            30,  # 30秒后重试
                            lambda: self._workflow_step_lis_query(sample_id)
                        )
                        return
                else:
                    # 没有LIS客户端实例，等待LIS连接
                    self.logger.warning(f"Sample {sample_id}: 没有LIS客户端实例，等待LIS连接后重试")
                    self._schedule_workflow_step(
                        sample_id,
                        'lis_query_retry',
                        30,  # 30秒后重试
                        lambda: self._workflow_step_lis_query(sample_id)
                    )
                    return
                
                # 检查测试项目是否可以开展
                valid_tests = []
                invalid_tests = []
                
                # 将test_inventory['tests']列表转换为字典，便于查找
                test_inventory_dict = {test['name']: test for test in self.test_inventory['tests']}
                
                for test in selected_tests:
                    # 检查项目是否定义
                    test_info = test_inventory_dict.get(test)
                    if not test_info:
                        invalid_tests.append((test, '未定义的测试项目'))
                        continue
                    
                    # 检查试剂是否充足
                    if test_info['count'] <= 0:
                        invalid_tests.append((test, '试剂不足'))
                        continue
                    
                    # 检查项目状态
                    if test_info['status'] != 1:  # 状态不是Green
                        invalid_tests.append((test, '项目状态异常'))
                        continue
                    
                    # 项目可以开展
                    valid_tests.append(test)
                
                # 更新样本的测试项目
                self.samples[sample_id]['tests'] = valid_tests
                self.samples[sample_id]['invalid_tests'] = invalid_tests
                self.samples[sample_id]['lis_asked'] = True
                
                if valid_tests:
                    self.logger.info(f"Sample {sample_id}: 有效测试项目: {valid_tests}")
                
                if invalid_tests:
                    self.logger.warning(f"Sample {sample_id}: 无效测试项目: {invalid_tests}")
                    
                    # 对于无效项目，立即生成ERROR结果
                    error_results = {}
                    for test, reason in invalid_tests:
                        error_results[test] = {
                            'value': 'ERROR',
                            'status': 'error',
                            'timestamp': time.time(),
                            'error_reason': reason,
                            'unit': '',
                            'flags': 'E'
                        }
                    
                    # 更新样本结果
                    self.samples[sample_id]['results'] = error_results
                    self.samples[sample_id]['status'] = 'completed'
                    
                    # 标记样本为已完成
                    self.samples[sample_id]['completed_time'] = time.time()
                    
                    # 通知LIS结果已生成
                    if hasattr(self, 'result_callback') and callable(self.result_callback):
                        try:
                            self.result_callback(sample_id, error_results)
                            self.logger.info(f"Sample {sample_id}: 已发送无效项目的ERROR结果给LIS")
                        except Exception as e:
                            self.logger.error(f"Error calling result callback: {str(e)}")
                
                # 记录最终的测试项目
                self.logger.info(f"Sample {sample_id}: 最终测试项目: {valid_tests}")
                
                # 保存valid_tests和invalid_tests供下一步使用
                has_valid_tests = len(valid_tests) > 0
            
            # 可选：如果有有效测试项目，异步生成结果（不影响UNLOAD流程）
            # 注意：准备UNLOAD步骤已在 _process_sample_workflow 中调度（3分钟后）
            if has_valid_tests:
                self._schedule_workflow_step(
                    sample_id,
                    'generate_results',
                    120,  # 2分钟后生成结果（在UNLOAD之后）
                    lambda: self._workflow_step_generate_results(sample_id, valid_tests, invalid_tests)
                )
                
        except Exception as e:
            self.logger.error(f"Sample {sample_id}: LIS查询步骤出错: {str(e)}")
            import traceback
            self.logger.error(f"Traceback: {traceback.format_exc()}")
    
    def _workflow_step_generate_results(self, sample_id, valid_tests, invalid_tests):
        """工作流步骤2: 生成测试结果
        
        注意：此方法不依赖于样本是否在内存中，即使样本已被UNLOAD，
        也能根据传入的测试项目列表生成结果并发送给LIS。
        
        Args:
            sample_id: 样本ID
            valid_tests: 有效测试项目列表
            invalid_tests: 无效测试项目列表
        """
        try:
            self.logger.info(f"Sample {sample_id}: 开始执行结果生成步骤")
            
            # 生成随机测试结果（不依赖于样本是否在内存中）
            results = {}
            
            # 创建测试项目字典以便查找
            test_inventory_dict = {test['name']: test for test in self.test_inventory['tests']}
            
            # 使用测试项目字典来查找测试项目信息
            for test in valid_tests:
                # 为每个测试项目生成随机结果
                test_info = test_inventory_dict.get(test, {})
                results[test] = {
                    'value': round(random.uniform(10, 100), 2),
                    'status': 'completed',
                    'timestamp': time.time(),
                    'unit': test_info.get('unit', ''),
                    'flags': ''
                }
            
            # 合并无效测试项目的ERROR结果
            if invalid_tests:
                for test, reason in invalid_tests:
                    results[test] = {
                        'value': 'ERROR',
                        'status': 'error',
                        'timestamp': time.time(),
                        'error_reason': reason,
                        'unit': '',
                        'flags': 'E'
                    }
            
            # 详细记录生成的测试项目和结果
            self.logger.info(f"Sample {sample_id}: 生成测试结果成功")
            self.logger.info(f"Sample {sample_id}: 生成的测试项目: {list(results.keys())}")
            for test_code, result in results.items():
                self.logger.info(f"Sample {sample_id}: 测试项目 {test_code} = {result['value']} {result.get('unit', '')}")
            
            # 如果样本仍在内存中，更新样本状态
            with self.sample_lock:
                if sample_id in self.samples:
                    self.samples[sample_id]['results'] = results
                    self.samples[sample_id]['status'] = 'completed'
                    self.samples[sample_id]['completed_time'] = time.time()
                    self.logger.info(f"Sample {sample_id}: 已更新内存中的样本结果")
                else:
                    self.logger.info(f"Sample {sample_id}: 样本已从内存中移除，跳过内存状态更新")
            
            # 通知LIS结果已生成（不依赖于样本是否在内存中）
            self.logger.info(f"Sample {sample_id}: 检查LIS客户端状态 - hasattr: {hasattr(self, 'lis_client')}, lis_client: {self.lis_client is not None if hasattr(self, 'lis_client') else 'N/A'}")
            if hasattr(self, 'lis_client') and self.lis_client:
                try:
                    # 从results中提取测试项目列表
                    test_items = list(results.keys())
                    self.logger.info(f"Sample {sample_id}: 准备发送结果给LIS，测试项目: {test_items}")
                    success, message = self.lis_client.send_result(sample_id, test_items)
                    self.logger.info(f"Sample {sample_id}: 已发送结果给LIS, 状态: {success}, 消息: {message}")
                    if success:
                        self.logger.info(f"Sample {sample_id}: 发送给LIS的测试项目: {test_items}")
                        for test_code in test_items:
                            result = results.get(test_code, {})
                            self.logger.info(f"Sample {sample_id}: 发送给LIS - {test_code} = {result.get('value')} {result.get('unit', '')}")
                except Exception as e:
                    self.logger.error(f"Error sending result to LIS: {str(e)}")
            else:
                self.logger.warning(f"Sample {sample_id}: LIS客户端未初始化或不可用，无法发送结果")
            
            # 结果生成完成，清理定时器记录
            with self.sample_timers_lock:
                if sample_id in self.sample_timers:
                    del self.sample_timers[sample_id]
                    
        except Exception as e:
            self.logger.error(f"Sample {sample_id}: 结果生成步骤出错: {str(e)}")
            import traceback
            self.logger.error(f"Traceback: {traceback.format_exc()}")
    
    def _workflow_step_ready_for_unload(self, sample_id):
        """工作流步骤: 准备UNLOAD
        
        根据协议，LOAD之后3分钟即可准备UNLOAD，不依赖于LIS问询状态和结果。
        
        Args:
            sample_id: 样本ID
        """
        try:
            self.logger.info(f"Sample {sample_id}: 开始执行准备UNLOAD步骤（LOAD后3分钟）")
            
            with self.sample_lock:
                if sample_id not in self.samples:
                    self.logger.warning(f"Sample {sample_id}: 样本不存在，跳过准备UNLOAD")
                    return
                
                # 更新样本状态为准备UNLOAD和completed
                self.samples[sample_id]['ready_for_unload'] = True
                self.samples[sample_id]['status'] = 'completed'
                
                # 增加已完成试管数量和可返回样本数量
                # 注意：这里假设样本在3分钟后即视为完成，不等待实际结果生成
                self.completed_tube_count += 1
                self.return_ready_count += 1
                
                self.logger.info(f"Sample {sample_id}: 已准备好UNLOAD（不依赖LIS结果），completed_tube_count={self.completed_tube_count}, return_ready_count={self.return_ready_count}")
            
            # 发送Transfer Status Response通知LAS
            if hasattr(self, 'las_server') and self.las_server:
                try:
                    # 发送IP0的状态
                    self.las_server.send_transfer_status_response(
                        interface_position_index=0,
                        ready_to_load=self.get_ready_to_load(0),
                        return_ready_count=self.return_ready_count
                    )
                    # 发送IP1的状态
                    self.las_server.send_transfer_status_response(
                        interface_position_index=1,
                        ready_to_load=self.get_ready_to_load(1),
                        return_ready_count=self.return_ready_count
                    )
                    self.logger.info(f"Sample {sample_id}: 已发送Transfer Status Response，return_ready_count={self.return_ready_count}")
                except Exception as e:
                    self.logger.error(f"Sample {sample_id}: 发送Transfer Status Response失败: {str(e)}")
            
            # 注意：不清理定时器记录，因为结果生成可能还在进行中
            # 结果生成步骤会自己清理定时器
                    
        except Exception as e:
            self.logger.error(f"Sample {sample_id}: 准备UNLOAD步骤出错: {str(e)}")
            import traceback
            self.logger.error(f"Traceback: {traceback.format_exc()}")
    
    def _process_sample_workflow(self, sample_id):
        """处理标本完整工作流 - 使用定时器调度，避免阻塞线程
        
        流程（根据协议，UNLOAD不依赖于LIS结果）：
        1. 标本LOAD后5秒，询问LIS工单（可选，异步执行，失败不影响后续步骤）
        2. 标本LOAD后1分钟，准备UNLOAD（必须执行，不依赖LIS结果）
        3. 标本LOAD后2分钟，生成测试结果（可选，异步执行）
        
        Args:
            sample_id: 样本ID
        """
        try:
            self.logger.info(f"Sample {sample_id}: 开始工作流处理（使用定时器调度，UNLOAD不依赖LIS结果）")
            
            # 步骤1: 调度5秒后询问LIS工单（可选，失败不影响UNLOAD）
            self._schedule_workflow_step(
                sample_id, 
                'lis_query', 
                5, 
                lambda: self._workflow_step_lis_query(sample_id)
            )
            
            # 步骤2: 调度1分钟后准备UNLOAD（必须执行，独立于LIS查询）
            # 无论LIS查询成功或失败，1分钟后都必须准备UNLOAD
            self._schedule_workflow_step(
                sample_id,
                'ready_for_unload',
                60,  # 1分钟 = 60秒
                lambda: self._workflow_step_ready_for_unload(sample_id)
            )
            
        except Exception as e:
            self.logger.error(f"Error processing sample workflow for {sample_id}: {str(e)}")
