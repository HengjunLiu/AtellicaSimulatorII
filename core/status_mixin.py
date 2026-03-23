#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
状态管理混入类 - 仪器健康状态、自动化接口状态、远程控制状态等
"""

from core.models import InstrumentHealth
from core.constants import (
    AutomationInterfaceStatus, LoadUnloadCommandStatus, RemoteControlStatus,
)


class StatusMixin:
    """状态管理相关方法"""

    def update_automation_interface_status(self, status):
        """更新自动化接口状态
        
        Args:
            status: 状态值（1: Green, 3: Red，4: Critical）
        """
        with self.status_lock:
            if self.automation_interface_status == status:
                return
            self.automation_interface_status = status
            self.logger.info(f"Updated automation interface status to {status}")
        
        # 调用LAS服务器的send_instrument_health_response方法
        if hasattr(self, 'las_server') and self.las_server:
            self.las_server.send_instrument_health_response()
    
    def update_instrument_process_status(self, status):
        """更新仪器处理状态
        
        Args:
            status: 状态值（1: Green, 2: Yellow, 3: Red）
        """
        with self.status_lock:
            if self.instrument_process_status == status:
                return
            self.instrument_process_status = status
            self.logger.info(f"Updated instrument process status to {status}")
    
    def update_lis_connection_status(self, status):
        """更新LIS连接状态
        
        Args:
            status: 状态值（1: Connected, 2: Disconnected）
        """
        with self.status_lock:
            if self.lis_connection_status == status:
                return
            self.lis_connection_status = status
            self.logger.info(f"Updated LIS connection status to {status}")

        # 调用LAS服务器的send_instrument_health_response方法
        if hasattr(self, 'las_server') and self.las_server:
            self.las_server.send_instrument_health_response()
    
    def update_remote_control_status(self, ip_index, status):
        """更新远程控制状态
        
        Args:
            ip_index: 接口位置索引（0或1）
            status: 状态值
        """
        with self.status_lock:
            if 0 <= ip_index < len(self.remote_control_status):
                if self.remote_control_status[ip_index] == status:
                    return
                self.remote_control_status[ip_index] = status
                self.logger.info(f"Updated remote control status for IP{ip_index} to {status}")

        # 调用LAS服务器的send_instrument_health_response方法
        if hasattr(self, 'las_server') and self.las_server:
            self.las_server.send_instrument_health_response()
    
    def update_lock_ownership(self, ip_index, ownership):
        """更新锁所有权
        
        Args:
            ip_index: 接口位置索引（0或1）
            ownership: 所有权值（1: Locked by Instrument, 2: Not Locked by Instrument）
        """
        with self.status_lock:
            if 0 <= ip_index < len(self.lock_ownership):
                self.lock_ownership[ip_index] = ownership
                self.logger.info(f"Updated lock ownership for IP{ip_index} to {ownership}")
    
    def get_load_unload_command_status(self, interface_positions):
        """获取装载/卸载命令状态
        
        Args:
            interface_positions: 接口位置（0或1）
            
        Returns:
            int: 命令状态码
        """
        with self.status_lock:
            if self.automation_interface_status == AutomationInterfaceStatus.CRITICAL:
                return LoadUnloadCommandStatus.ERROR_LOCK_CARRIER
            elif self.automation_interface_status == AutomationInterfaceStatus.RED:
                return LoadUnloadCommandStatus.ERROR_AUTOMATION_INTERFACE
            elif self.remote_control_status[interface_positions] == RemoteControlStatus.ONLINE:
                return LoadUnloadCommandStatus.INTERFACE_OFFLINE
            else:
                return LoadUnloadCommandStatus.SUCCESS
    
    def get_instrument_health(self):
        """获取仪器健康状态
        
        Returns:
            InstrumentHealth: 仪器健康状态
        """
        with self.status_lock:
            return InstrumentHealth(
                automation_interface_status=self.automation_interface_status,
                instrument_process_status=self.instrument_process_status,
                lis_connection_status=self.lis_connection_status,
                interface_positions=self.interface_positions,
                remote_control_status=self.remote_control_status.copy(),
                lock_ownership=self.lock_ownership.copy(),
                processing_backlog=self.processing_backlog,
                sample_acquisition_delay=self.sample_acquisition_delay,
                on_board_tube_count=self.on_board_tube_count,
                completed_tube_count=self.completed_tube_count,
            )
    
    def get_status_summary(self):
        """获取状态摘要
        
        Returns:
            dict: 状态摘要
        """
        with self.status_lock:
            return {
                'automation_interface_status': self.automation_interface_status,
                'instrument_process_status': self.instrument_process_status,
                'lis_connection_status': self.lis_connection_status,
                'on_board_tube_count': self.on_board_tube_count,
                'completed_tube_count': self.completed_tube_count
            }
