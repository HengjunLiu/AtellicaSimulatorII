#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
队列管理混入类 - 样本装载队列、就绪状态、卸载查询等
"""

from core.models import CarrierInfo


class QueueMixin:
    """队列管理相关方法"""

    def add_to_queue(self, interface_position_index, carrier_occupancy, sample_id, sample_priority, tube_height, tube_diameter):
        """添加样本到队列
        
        Args:
            interface_position_index: 接口位置索引
            carrier_occupancy: carrier占用类型
            sample_id: 样本ID
            sample_priority: 样本优先级
            tube_height: 试管高度
            tube_diameter: 试管直径
            
        Returns:
            bool: 是否成功添加
        """
        with self.sample_lock:
            if interface_position_index not in self.queues:
                return False
            
            carrier_info = CarrierInfo(
                carrier_occupancy=carrier_occupancy,
                sample_id=sample_id,
                sample_priority=sample_priority,
                tube_height=tube_height,
                tube_diameter=tube_diameter,
            )
            
            self.queues[interface_position_index].append(carrier_info)
            
            # 设置 ready_to_load 为 True，表示可以接收标本
            self.ready_to_load[interface_position_index] = True
            
            self.logger.info(f"Added to queue IP{interface_position_index}: SampleID={sample_id}, Occupancy={carrier_occupancy}, ReadyToLoad=True")
            return True
    
    def skip_from_queue(self, interface_position_index, carrier_occupancy, sample_id, in_queue):
        """从队列中跳过样本
        
        Args:
            interface_position_index: 接口位置索引
            carrier_occupancy: carrier占用类型
            sample_id: 样本ID
            in_queue: 是否在队列中
            
        Returns:
            bool: 是否成功跳过
        """
        with self.sample_lock:
            if interface_position_index not in self.queues:
                return False
            
            # 查找匹配的carrier并移除
            for i, carrier in enumerate(self.queues[interface_position_index]):
                if (carrier['sample_id'] == sample_id and 
                    carrier['carrier_occupancy'] == carrier_occupancy):
                    self.queues[interface_position_index].pop(i)
                    self.logger.info(f"Skipped from queue IP{interface_position_index}: SampleID={sample_id}")
                    return True
            
            return False
    
    def clear_queue(self, interface_position_index):
        """清除队列
        
        Args:
            interface_position_index: 接口位置索引
            
        Returns:
            bool: 是否成功清除
        """
        with self.sample_lock:
            if interface_position_index not in self.queues:
                return False
            
            # 不清除锁定的carrier
            if self.locked_carriers[interface_position_index] is not None:
                self.logger.warning(f"Cannot clear queue IP{interface_position_index}: carrier is locked")
                return False
            
            count = len(self.queues[interface_position_index])
            self.queues[interface_position_index] = []
            
            self.logger.info(f"Cleared queue IP{interface_position_index}: {count} carriers removed")
            return True
    
    def get_queue_info(self, interface_position_index):
        """获取队列信息

        Args:
            interface_position_index: 接口位置索引

        Returns:
            list: 队列中的carrier列表
        """
        with self.sample_lock:
            return self.queues.get(interface_position_index, []).copy()

    def remove_sample_from_queue(self, sample_id, interface_position_index=None):
        """从队列中删除样本信息

        Args:
            sample_id: 样本ID
            interface_position_index: 接口位置索引（可选），0=IP0, 1=IP1
                                       如果为None，则搜索所有队列

        Returns:
            bool: 是否成功删除
        """
        try:
            # 注意：不在此方法内获取sample_lock，因为调用者（如process_load_unload）已经持有该锁
            # 避免死锁问题
            if interface_position_index is not None:
                    # 从指定队列中删除
                    if interface_position_index not in self.queues:
                        self.logger.warning(f"Queue IP{interface_position_index} does not exist")
                        return False

                    queue = self.queues[interface_position_index]
                    for i, carrier in enumerate(queue):
                        if carrier.get('sample_id') == sample_id:
                            queue.pop(i)
                            self.logger.info(f"Sample {sample_id}: 已从IP{interface_position_index}队列中删除")
                            return True

                    self.logger.warning(f"Sample {sample_id}: 在IP{interface_position_index}队列中未找到")
                    return False
            else:
                # 搜索所有队列
                for ip_index, queue in self.queues.items():
                    for i, carrier in enumerate(queue):
                        if carrier.get('sample_id') == sample_id:
                            queue.pop(i)
                            self.logger.info(f"Sample {sample_id}: 已从IP{ip_index}队列中删除")
                            return True

                self.logger.warning(f"Sample {sample_id}: 在任何队列中都未找到")
                return False

        except Exception as e:
            self.logger.error(f"从队列删除样本 {sample_id} 时发生错误: {str(e)}")
            return False

    def get_ready_to_load(self, interface_position_index=None):
        """获取就绪装载状态
        
        Args:
            interface_position_index: 接口位置索引（可选），0=IP0, 1=IP1
            
        Returns:
            int: 0=未就绪, 1=就绪
        """
        with self.sample_lock:
            if interface_position_index is not None:
                # 根据接口位置索引返回对应预设值
                if interface_position_index == 0:
                    return 1 if self.ready_to_load[0] else 0
                elif interface_position_index == 1:
                    return 1 if self.ready_to_load[1] else 0
                else:
                    return 0  # 无效索引返回未就绪
            else:
                # 保持向后兼容，返回整体就绪状态
                return 1 if any(self.ready_to_load.values()) else 0
    
    def get_return_ready_count(self):
        """获取可返回样本数量
        
        Returns:
            int: 可返回样本数量
        """
        with self.sample_lock:
            return self.return_ready_count
    
    def get_next_sample_to_unload(self):
        """获取下一个要卸载的样本
        
        Returns:
            str: 样本ID，如果没有则返回空字符串
        """
        with self.sample_lock:
            if self.return_ready_count > 0:
                # 查找已完成且准备好UNLOAD的样本
                for sid, sample in self.samples.items():
                    if sample['status'] == 'completed' and 'unloaded' not in sample and sample.get('ready_for_unload', False):
                        return sid
            return ""
