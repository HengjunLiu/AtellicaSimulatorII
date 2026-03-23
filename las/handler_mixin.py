#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
消息处理器混入类 - uRAP协议请求处理、响应发送、广播通知
"""

import struct
import socket
import threading
import time
import binascii


class MessageHandlerMixin:
    """uRAP消息处理相关方法"""

    def _send_load_unload_response(self, conn, interface_position_index=0, actual_sample_id=""):
        """发送LOAD_UNLOAD_RESPONSE消息
        
        Args:
            conn: 连接 socket
            interface_position_index: 接口位置索引，默认IP0
            actual_sample_id: 实际的样本ID，用于填充到响应消息中
        """
        try:
            # 获取相关状态
            health_status = self.core.get_instrument_health()
            ready_to_load = self.core.get_ready_to_load(interface_position_index)
            return_ready_count = self.core.get_return_ready_count()
            
            # 构建响应消息体 - 根据实际情况动态填充
            load_sample_id = actual_sample_id  # 使用传入的实际样本ID
            unload_sample_id = ""  # 暂时为空，可根据实际情况获取
            
            load_sample_id_len = len(load_sample_id)
            load_sample_id_bytes = load_sample_id.encode('ascii')
            load_status = 2  # 2=error performing Load command(Lock Carrier in place)
            
            unload_sample_id_len = len(unload_sample_id)
            unload_sample_id_bytes = unload_sample_id.encode('ascii')
            unload_status = 2  # 2=error performing Unload command(Lock Carrier in place)
            
            sample_status = 0  # 0=No Sample Present
            onboard_count = health_status['on_board_tube_count']
            completed_count = health_status['completed_tube_count']
            
            body = struct.pack(
                f'!B B {load_sample_id_len}s B B {unload_sample_id_len}s B B H H B H',
                interface_position_index,
                load_sample_id_len,
                load_sample_id_bytes,
                load_status,
                unload_sample_id_len,
                unload_sample_id_bytes,
                unload_status,
                sample_status,
                onboard_count,
                completed_count,
                ready_to_load,
                return_ready_count
            )
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_LOAD_UNLOAD_RESPONSE,
                body
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'interface_position': interface_position_index,
                'load_sample_id': load_sample_id_bytes.hex(),
                'load_status': load_status,
                'unload_sample_id': unload_sample_id_bytes.hex(),
                'unload_status': unload_status,
                'sample_status': sample_status,
                'onboard_count': onboard_count,
                'completed_count': completed_count,
                'ready_to_load': ready_to_load,
                'return_ready_count': return_ready_count
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            self.logger.info(f"LAS load/unload response sent, SeqID=0x{sequence_id:04x}")
            self.logger.log_las(f"Load/Unload response sent, SeqID=0x{sequence_id:04x}")
            
        except Exception as e:
            self.logger.error(f"Error sending LAS load/unload response: {str(e)}")
            self.logger.log_las(f"Error sending load/unload response: {str(e)}")

    def _handle_instrument_health_request(self, conn, header):
        """处理仪器健康请求
        
        Args:
            conn: 连接 socket
            header: 消息头
        """
        try:
            # 获取仪器健康状态
            health_status = self.core.get_instrument_health()
            
            # 构建响应消息体
            body = struct.pack(
                '!BBBB B',
                health_status['automation_interface_status'],
                health_status['instrument_process_status'],
                0,  # 额外的字节，值为0
                health_status['lis_connection_status'],
                health_status['interface_positions']
            )
            
            # 添加接口位置状态（与真实ATS一致：总是发送所有接口状态）
            # 固定发送2个接口的状态（IP0和IP1）
            for i in range(2):
                remote_status = health_status['remote_control_status'][i] if i < len(health_status['remote_control_status']) else 1
                lock_ownership = health_status['lock_ownership'][i] if i < len(health_status['lock_ownership']) else 2
                body += struct.pack('!BB', remote_status, lock_ownership)
            
            # 添加处理积压、样本获取延迟、在线试管数量、已完成试管数量
            body += struct.pack(
                '!HHHH',
                health_status['processing_backlog'],
                health_status['sample_acquisition_delay'],
                health_status['on_board_tube_count'],
                health_status['completed_tube_count']
            )
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_INSTRUMENT_HEALTH_RESPONSE,
                body,
                return_sequence_id=header['sequence_id'],
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{header['sequence_id']:04x}",
                'automation_interface_status': f"0x{health_status['automation_interface_status']:04x}",
                'instrument_process_status': f"0x{health_status['instrument_process_status']:04x}",
                'lis_connection_status': f"0x{health_status['lis_connection_status']:04x}",
                'interface_positions': health_status['interface_positions'],
                'on_board_tube_count': health_status['on_board_tube_count'],
                'completed_tube_count': health_status['completed_tube_count']
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            self.logger.info(f"LAS instrument health response sent, SeqID=0x{sequence_id:04x}")
            self.logger.log_las(f"Instrument health response sent, SeqID=0x{sequence_id:04x}")
            
        except Exception as e:
            self.logger.error(f"Error handling LAS instrument health request: {str(e)}")
            self.logger.log_las(f"Error handling instrument health request: {str(e)}")
    
    def _handle_test_inventory_request(self, conn, header):
        """处理测试库存请求
        
        Args:
            conn: 连接 socket
            header: 消息头
        """
        try:
            # 获取测试库存
            test_inventory = self.core.get_test_inventory()
            tests = test_inventory['tests']
            test_count = len(tests)
            
            # 构建响应消息体
            body = struct.pack('!H', test_count)
            
            # 添加每个测试项目
            test_details = []
            for test in tests:
                test_name = test['name'].encode('ascii')
                # 格式：Length(1B) + Name(变长) + Count(2B) + Status(1B)
                body += struct.pack(f'!B {len(test_name)}s H B',
                                  len(test_name),
                                  test_name,
                                  test['count'],
                                  test['status'])
                test_details.append(f"{test['name']}={test['count']}")
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_TEST_INVENTORY_RESPONSE,
                body,
                return_sequence_id=header['sequence_id'],
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{header['sequence_id']:04x}"
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            # 记录详细的测试库存信息
            test_details_str = ', '.join(test_details)
            self.logger.info(f"LAS test inventory response sent, SeqID=0x{sequence_id:04x}, Tests={test_count}, Details=[{test_details_str}]")
            self.logger.log_las(f"Test inventory response sent, SeqID=0x{sequence_id:04x}, Tests={test_count}, Details=[{test_details_str}]")
            
        except Exception as e:
            self.logger.error(f"Error handling LAS test inventory request: {str(e)}")
            self.logger.log_las(f"Error handling test inventory request: {str(e)}")
    
    def _handle_onboard_sample_info_request(self, conn, header):
        """处理在线样本信息请求
        
        Args:
            conn: 连接 socket
            header: 消息头
        """
        try:
            # 获取所有样本信息
            samples = self.core.get_all_samples()
            onboard_samples = [sample for sample in samples.values() if sample['status'] not in ['ejected', 'unloaded']]
            onboard_count = len(onboard_samples)
            
            # 构建响应消息体
            body = struct.pack('!H', onboard_count)
            
            # 添加每个在线样本
            for sample in onboard_samples:
                sample_id = sample['sample_id'].encode('ascii')
                body += struct.pack(f'!B {len(sample_id)}s',
                                  len(sample_id),
                                  sample_id)
            
            # 添加已移除样本数量和ID
            with self.removed_samples_lock:
                removed_count = len(self.removed_samples)
                body += struct.pack('!H', removed_count)
                
                # 添加每个已移除样本
                for removed_sample_id in self.removed_samples:
                    sample_id_bytes = removed_sample_id.encode('ascii')
                    body += struct.pack(f'!B {len(sample_id_bytes)}s',
                                      len(sample_id_bytes),
                                      sample_id_bytes)
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_ONBOARD_SAMPLE_INFO_RESPONSE,
                body,
                return_sequence_id=header['sequence_id'],
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{header['sequence_id']:04x}", 
                'onboard_count': onboard_count
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            self.logger.info(f"LAS onboard sample info response sent, SeqID=0x{sequence_id:04x}, Samples={onboard_count}")
            self.logger.log_las(f"Onboard sample info response sent, SeqID=0x{sequence_id:04x}, Samples={onboard_count}")
            
        except Exception as e:
            self.logger.error(f"Error handling LAS onboard sample info request: {str(e)}")
            self.logger.log_las(f"Error handling onboard sample info request: {str(e)}")
    
    def send_onboard_sample_info_message(self, conn=None, header=None, include_removed=False, track_message=False):
        """发送Onboard Sample Info消息（统一方法）
        
        该方法合并了响应发送和通知发送的功能，支持以下模式：
        1. 请求响应模式：传入conn和header，回复特定请求
        2. 广播通知模式：不传入conn，向所有连接发送通知
        3. 包含已移除样本：设置include_removed=True，包含removed_samples列表
        
        Args:
            conn: 目标连接socket，为None时发送到所有连接
            header: 请求消息头，用于设置return_sequence_id
            include_removed: 是否包含已移除样本信息
            track_message: 是否跟踪消息状态
            
        Returns:
            bool: 发送成功返回True，失败返回False
        """
        try:
            # 检查连接状态，仅在connected状态下发送
            if self.conversation_status != self.CONVERSATION_STATUS_CONNECTED:
                self.logger.warning(f"Cannot send onboard sample info message: not in connected state (current state: {self.conversation_status})")
                return False
            
            with self.connection_lock:
                # 确定目标连接列表
                if conn is not None:
                    target_connections = [conn]
                else:
                    target_connections = self.connections
                
                if not target_connections:
                    self.logger.warning("No LAS connections available, cannot send onboard sample info message")
                    return False
                
                # 获取所有样本
                samples = self.core.get_all_samples()
                onboard_samples = [sample for sample in samples.values() if sample['status'] not in ['unloaded', 'ejected']]
                onboard_count = len(onboard_samples)
                
                # 构建响应消息体
                body = struct.pack('!H', onboard_count)
                
                # 添加每个在线样本
                for sample in onboard_samples:
                    sample_id = sample['sample_id'].encode('ascii')
                    body += struct.pack(f'!B {len(sample_id)}s',
                                      len(sample_id),
                                      sample_id)
                
                # 添加已移除样本信息（如果启用）
                removed_count = 0
                if include_removed:
                    with self.removed_samples_lock:
                        removed_count = len(self.removed_samples)
                        body += struct.pack('!H', removed_count)
                        
                        # 添加每个已移除样本
                        for removed_sample_id in self.removed_samples:
                            sample_id_bytes = removed_sample_id.encode('ascii')
                            body += struct.pack(f'!B {len(sample_id_bytes)}s',
                                              len(sample_id_bytes),
                                              sample_id_bytes)
                else:
                    # 不包含已移除样本，只添加数量0
                    body += struct.pack('!H', 0)
                
                # 发送到目标连接
                for target_conn in target_connections:
                    # 构建完整消息
                    if header is not None:
                        # 请求响应模式，设置return_sequence_id
                        message, sequence_id = self._build_message(
                            self.MSG_TYPE_ONBOARD_SAMPLE_INFO_RESPONSE,
                            body,
                            return_sequence_id=header['sequence_id'],
                            track_message=track_message
                        )
                        
                        # 记录发送的原始数据
                        message_hex = binascii.hexlify(message).decode('ascii')
                        extra_info = {
                            'sequence_id': f"0x{sequence_id:04x}",
                            'return_sequence_id': f"0x{header['sequence_id']:04x}",
                            'onboard_count': onboard_count
                        }                       
                    else:
                        # 广播通知模式，不设置return_sequence_id
                        message, sequence_id = self._build_message(
                            self.MSG_TYPE_ONBOARD_SAMPLE_INFO_RESPONSE,
                            body,
                            track_message=track_message
                        )
                       
                        # 记录发送的原始数据
                        message_hex = binascii.hexlify(message).decode('ascii')
                        extra_info = {
                            'sequence_id': f"0x{sequence_id:04x}",
                            'onboard_count': onboard_count
                        }
                    
                    self.logger.log_las_raw('SENT', message_hex, extra_info)
                    # 发送消息
                    target_conn.sendall(message)
                    
                    # 记录日志
                    if include_removed:
                        self.logger.info(f"LAS onboard sample info message sent, SeqID=0x{sequence_id:04x}, Samples={onboard_count}, Removed={removed_count}")
                        self.logger.log_las(f"Onboard sample info message sent, SeqID=0x{sequence_id:04x}, Samples={onboard_count}, Removed={removed_count}")
                    else:
                        self.logger.info(f"LAS onboard sample info message sent, SeqID=0x{sequence_id:04x}, Samples={onboard_count}")
                        self.logger.log_las(f"Onboard sample info message sent, SeqID=0x{sequence_id:04x}, Samples={onboard_count}")
                
                return True
                    
        except Exception as e:
            self.logger.error(f"Error sending onboard sample info message: {str(e)}")
            self.logger.log_las(f"Error sending onboard sample info message: {str(e)}")
            return False
    
    def _handle_consumable_inventory_request(self, conn, header):
        """处理耗材库存请求
        
        Args:
            conn: 连接 socket
            header: 消息头
        """
        try:
            # 获取耗材库存
            consumable_inventory = self.core.get_consumable_inventory()
            modules = consumable_inventory['modules']
            module_count = len(modules)
            
            # 构建响应消息体
            body = struct.pack('!B', module_count)
            
            # 记录详细的耗材信息
            module_details = []
            
            # 添加每个模块的耗材信息
            for module in modules:
                module_id = module['id'].encode('ascii')
                consumables = module['consumables']
                consumable_count = len(consumables)
                
                body += struct.pack(f'!B {len(module_id)}s B',
                                  len(module_id),
                                  module_id,
                                  consumable_count)
                
                # 添加每个耗材
                consumable_details = []
                for consumable in consumables:
                    body += struct.pack('!BB',
                                      consumable['id'],
                                      consumable['status'])
                    consumable_details.append(f"ID{consumable['id']}=St{consumable['status']}")
                
                module_details.append(f"{module['id']}[{consumable_count}]:[{', '.join(consumable_details)}]")
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_CONSUMABLE_INVENTORY_RESPONSE,
                body,
                return_sequence_id=header['sequence_id'],
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{header['sequence_id']:04x}"
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            # 记录详细的耗材信息
            module_details_str = '; '.join(module_details)
            self.logger.info(f"LAS consumable inventory response sent, SeqID=0x{sequence_id:04x}, Modules={module_count}, Details=[{module_details_str}]")
            self.logger.log_las(f"Consumable inventory response sent, SeqID=0x{sequence_id:04x}, Modules={module_count}, Details=[{module_details_str}]")
            
        except Exception as e:
            self.logger.error(f"Error handling LAS consumable inventory request: {str(e)}")
            self.logger.log_las(f"Error handling consumable inventory request: {str(e)}")
    
    def _handle_transfer_status_request(self, conn, header, body):
        """处理传输状态请求
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
        """
        try:
            # 获取传输状态
            health_status = self.core.get_instrument_health()
            
            # 从请求消息体中获取Interface Position Index字段
            interface_position_index = body[0] if body else 0
            
            # 获取核心模块的队列信息
            ready_to_load = self.core.get_ready_to_load(interface_position_index)
            return_ready_count = self.core.get_return_ready_count()
            
            # 构建响应消息体（针对请求中的接口位置）
            body = struct.pack(
                '!B H H',
                interface_position_index,
                ready_to_load,       # Ready to Load (2字节)
                return_ready_count   # Return Ready Count (2字节)
            )
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_TRANSFER_STATUS_RESPONSE,
                body,
                return_sequence_id=header['sequence_id'],
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{header['sequence_id']:04x}",
                'interface_position_index': interface_position_index,
                'ready_to_load': ready_to_load,
                'return_ready_count': return_ready_count
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            self.logger.info(f"LAS transfer status response sent, SeqID=0x{sequence_id:04x}, IP={interface_position_index}, ReadyToLoad={ready_to_load}, ReturnReady={return_ready_count}")
            self.logger.log_las(f"Transfer status response sent, SeqID=0x{sequence_id:04x}, IP={interface_position_index}, ReadyToLoad={ready_to_load}, ReturnReady={return_ready_count}")
            
        except Exception as e:
            self.logger.error(f"Error handling LAS transfer status request: {str(e)}")
            self.logger.log_las(f"Error handling transfer status request: {str(e)}")
    
    def _handle_add_queue_request(self, conn, header, body):
        """处理添加队列请求
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
        """
        try:
            # 解析请求消息体
            offset = 0
            interface_position_index = body[offset]
            offset += 1
            
            carrier_occupancy = body[offset]
            offset += 1
            
            sample_id_len = body[offset]
            offset += 1
            
            sample_id = ''
            if sample_id_len > 0:
                sample_id = body[offset:offset+sample_id_len].decode('ascii')
                offset += sample_id_len
            
            sample_priority = body[offset]
            offset += 1
            
            tube_height = body[offset]
            offset += 1
            
            tube_diameter = body[offset]
            
            # 添加到核心队列
            success = self.core.add_to_queue(
                interface_position_index,
                carrier_occupancy,
                sample_id,
                sample_priority,
                tube_height,
                tube_diameter
            )
            
            # 构建响应消息体
            response_body = struct.pack(
                f'!B B {len(sample_id)}s B',
                interface_position_index,
                sample_id_len,
                sample_id.encode('ascii'),
                1 if success else 0  # Command Status: 0x01=成功
            )
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_ADD_QUEUE_RESPONSE,
                response_body,
                return_sequence_id=header['sequence_id'],
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{header['sequence_id']:04x}",
                'interface_position_index': interface_position_index,
                'carrier_occupancy': carrier_occupancy,
                'sample_id': sample_id,
                'success': success
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            self.logger.info(f"LAS add queue response sent, SeqID=0x{sequence_id:04x}, SampleID={sample_id}, Status={'Success' if success else 'Failed'}")
            self.logger.log_las(f"Add queue response sent, SeqID=0x{sequence_id:04x}")
            
        except Exception as e:
            self.logger.error(f"Error handling LAS add queue request: {str(e)}")
            self.logger.log_las(f"Error handling add queue request: {str(e)}")
    
    def _handle_skip_queue_request(self, conn, header, body):
        """处理跳过队列请求
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
        """
        try:
            # 解析请求消息体
            offset = 0
            interface_position_index = body[offset]
            offset += 1
            
            carrier_occupancy = body[offset]
            offset += 1
            
            sample_id_len = body[offset]
            offset += 1
            
            sample_id = ''
            if sample_id_len > 0:
                sample_id = body[offset:offset+sample_id_len].decode('ascii')
                offset += sample_id_len
            
            in_queue = body[offset]
            offset += 1
            
            tube_height = body[offset]
            offset += 1
            
            tube_diameter = body[offset]
            
            # 从队列中跳过
            success = self.core.skip_from_queue(
                interface_position_index,
                carrier_occupancy,
                sample_id,
                in_queue
            )
            
            # 构建响应消息体
            response_body = struct.pack(
                f'!B B {len(sample_id)}s B',
                interface_position_index,
                sample_id_len,
                sample_id.encode('ascii'),
                1 if success else 0  # Command Status: 0x01=成功
            )
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_SKIP_QUEUE_RESPONSE,
                response_body,
                return_sequence_id=header['sequence_id'],
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{header['sequence_id']:04x}",
                'interface_position_index': interface_position_index,
                'carrier_occupancy': carrier_occupancy,
                'sample_id': sample_id,
                'in_queue': in_queue,
                'success': success
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            self.logger.info(f"LAS skip queue response sent, SeqID=0x{sequence_id:04x}, SampleID={sample_id}, Status={'Success' if success else 'Failed'}")
            self.logger.log_las(f"Skip queue response sent, SeqID=0x{sequence_id:04x}")
            
        except Exception as e:
            self.logger.error(f"Error handling LAS skip queue request: {str(e)}")
            self.logger.log_las(f"Error handling skip queue request: {str(e)}")
    
    def _handle_clear_queue_request(self, conn, header, body):
        """处理清除队列请求
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
        """
        try:
            # 解析请求消息体中的Interface Position Index
            interface_position_index = body[0] if body else 0
            
            # 清除队列
            success = self.core.clear_queue(interface_position_index)
            
            # 构建响应消息体
            body = struct.pack(
                '!BB',
                interface_position_index,
                1 if success else 0  # Command Status: 0x01=成功
            )
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_CLEAR_QUEUE_RESPONSE,
                body,
                return_sequence_id=header['sequence_id'],
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{header['sequence_id']:04x}",
                'interface_position_index': interface_position_index,
                'success': success
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            conn.sendall(message)
            
            self.logger.info(f"LAS clear queue response sent, SeqID=0x{sequence_id:04x}, IP={interface_position_index}, Status={'Success' if success else 'Failed'}")
            self.logger.log_las(f"Clear queue response sent, SeqID=0x{sequence_id:04x}")
            
        except Exception as e:
            self.logger.error(f"Error handling LAS clear queue request: {str(e)}")
            self.logger.log_las(f"Error handling clear queue request: {str(e)}")
    
    def _handle_load_unload_request(self, conn, header, body, manual_complete=False):
        """处理装载/卸载请求
        
        Args:
            conn: 连接 socket
            header: 消息头
            body: 消息体
            manual_complete: 是否已通过手动操作完成
        """
        try:
            # 解析请求消息体
            offset = 0
            interface_position_index = body[offset]
            offset += 1
            
            carrier_occupancy = body[offset]
            offset += 1
            
            sample_id_len = body[offset]
            offset += 1
            
            sample_id = ''
            if sample_id_len > 0:
                sample_id = body[offset:offset+sample_id_len].decode('ascii')
                offset += sample_id_len
            
            # 协议要求：样本ID最大长度为20个字符
            if len(sample_id) > 20:
                self.logger.warning(f"{request_type.upper()}请求被拒绝：样本ID长度超过20个字符")
                self.logger.log_las(f"{request_type.upper()} request rejected: Sample ID too long (max 20 chars)")
                # 发送错误响应 - 状态码 0x08 (Unsupported Sample ID)
                self._send_load_unload_error_response(
                    conn, header, interface_position_index,
                    status=8  # Unable to perform command: Unsupported Sample ID
                )
                return
            
            tube_height = body[offset]
            offset += 1
            
            tube_diameter = body[offset]
            offset += 1
            
            elapsed_time = struct.unpack_from('!H', body, offset)[0]
            
            # 确定请求类型
            request_type = 'load' if interface_position_index == 0x00 else 'unload'
            
            # 检查carrier是否已被锁定
            if self.core.locked_carriers[interface_position_index] is not None:
                self.logger.warning(f"{request_type.upper()}请求被拒绝：IP{interface_position_index}的carrier已被锁定")
                self.logger.log_las(f"{request_type.upper()} request rejected: Carrier locked for IP{interface_position_index}")
                self._send_load_unload_error_response(
                    conn, header, interface_position_index,
                    status=2  # Error: Lock Carrier in place
                )
                return
            
            # 检查该接口位置是否已有待处理请求
            if self.pending_requests[interface_position_index]:
                self.logger.warning(f"{request_type.upper()}请求被拒绝：IP{interface_position_index}已有待处理请求")
                self.logger.log_las(f"{request_type.upper()} request rejected: Pending request exists for IP{interface_position_index}")
                self._send_load_unload_error_response(
                    conn, header, interface_position_index,
                    status=2  # Error: Lock Carrier in place
                )
                return
            
            # 检查是否重复请求（相同序列号）
            seq_id = header['sequence_id']
            for req in self.pending_requests[interface_position_index]:
                if req['header']['sequence_id'] == seq_id:
                    self.logger.warning(f"{request_type.upper()}请求重复：SeqID=0x{seq_id:04x}")
                    return
            
            # UNLOAD请求验证
            if request_type == 'unload':
                target_sample_id = sample_id if sample_id else self.core.get_next_sample_to_unload()
                if not target_sample_id:
                    self.logger.warning(f"UNLOAD请求被拒绝：无待卸载样本")
                    self.logger.log_las(f"UNLOAD request rejected: No sample ready for unload")
                    self._send_load_unload_error_response(
                        conn, header, interface_position_index,
                        status=6  # Unload Skipped
                    )
                    return
            
            # 获取要显示的样本ID
            display_sample_id = sample_id
            if request_type == 'unload':
                display_sample_id = self.core.get_next_sample_to_unload()
            
            # 打印调试日志
            self.logger.info(f"DEBUG - manual_complete: {manual_complete}, self.ui: {self.ui is not None}")
            self.logger.info(f"DEBUG - Request type: {request_type}, IP: {interface_position_index}, SampleID: {display_sample_id}")
            
            # 对于LOAD/UNLOAD请求，等待手动操作完成
            if not manual_complete and self.ui:
                prompt_shown = self.ui._show_manual_prompt(request_type, interface_position_index, display_sample_id)
                
                if not prompt_shown:
                    self.logger.warning(f"UI busy, queuing {request_type} request for IP{interface_position_index}")
                    self.pending_requests[interface_position_index].append({
                        'conn': conn,
                        'header': header,
                        'body': body,
                        'timestamp': time.time(),
                        'waiting_for_ui': True
                    })
                    return
                
                self.pending_requests[interface_position_index].append({
                    'conn': conn,
                    'header': header,
                    'body': body,
                    'timestamp': time.time()
                })
                
                self.logger.info(f"LAS manual operation requested: {request_type} for IP{interface_position_index}, SampleID={display_sample_id}")
                self.logger.log_las(f"Manual operation requested: {request_type} for IP{interface_position_index}, SampleID={display_sample_id}")
                return
            
            # 处理装载/卸载请求
            self.logger.info(f"调用process_load_unload: IP={interface_position_index}, sample_id={sample_id}")
            load_result, unload_result, sample_status, onboard_count, completed_count, ready_to_load, return_ready_count = self.core.process_load_unload(
                interface_position_index,
                carrier_occupancy,
                sample_id,
                tube_height,
                tube_diameter,
                elapsed_time
            )
            self.logger.info(f"process_load_unload返回: load_result={load_result}, unload_result={unload_result}")
            
            # 确保load_result和unload_result被正确初始化
            if load_result is None:
                load_result = {'sample_id': sample_id, 'status': 1}
            if unload_result is None:
                unload_result = {'sample_id': '', 'status': 1}
            
            # 转换ready_to_load为整数
            if isinstance(ready_to_load, dict):
                ready_to_load = 1 if ready_to_load[interface_position_index] else 0
            
            # 确保load_result包含sample_id
            if 'sample_id' not in load_result or not load_result['sample_id']:
                load_result['sample_id'] = sample_id
            
            # 构建响应消息体
            load_sample_id_full = load_result.get('sample_id', '') if load_result else ''
            load_sample_id_bytes = load_sample_id_full[:24].encode('ascii')
            load_sample_id_len = len(load_sample_id_bytes)
            self.logger.info(f"DEBUG Load Sample ID: full={load_sample_id_full}, encoded={load_sample_id_bytes}, len={load_sample_id_len}")
            
            unload_sample_id_full = unload_result.get('sample_id', '') if unload_result else ''
            unload_sample_id_bytes = unload_sample_id_full[:24].encode('ascii')
            unload_sample_id_len = len(unload_sample_id_bytes)
            self.logger.info(f"DEBUG Unload Sample ID: full={unload_sample_id_full}, encoded={unload_sample_id_bytes}, len={unload_sample_id_len}")
            
            body = struct.pack(
                f'!B B {load_sample_id_len}s B B {unload_sample_id_len}s B B H H B H',
                interface_position_index,
                load_sample_id_len,
                load_sample_id_bytes,
                load_result.get('status', 1) if load_result else 1,
                unload_sample_id_len,
                unload_sample_id_bytes,
                unload_result.get('status', 1) if unload_result else 1,
                sample_status,
                onboard_count,
                completed_count,
                ready_to_load,
                return_ready_count
            )
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_LOAD_UNLOAD_RESPONSE,
                body,
                return_sequence_id=header['sequence_id'],
                track_message=True
            )
            
            # 记录发送的原始数据
            message_hex = binascii.hexlify(message).decode('ascii')
            extra_info = {
                'sequence_id': f"0x{sequence_id:04x}",
                'return_sequence_id': f"0x{header['sequence_id']:04x}",
                'interface_position_index': interface_position_index,
                'load_sample': load_result.get('sample_id', 'N/A'),
                'load_status': load_result.get('status', 1) if load_result else 1,
                'unload_sample': unload_result.get('sample_id', 'N/A'),
                'unload_status': unload_result.get('status', 1) if unload_result else 1,
                'sample_status': sample_status,
                'onboard_count': onboard_count,
                'completed_count': completed_count,
                'ready_to_load': ready_to_load,
                'return_ready_count': return_ready_count
            }
            self.logger.log_las_raw('SENT', message_hex, extra_info)
            
            # 发送消息
            self.logger.info(f"准备发送响应: conn={conn}, message_len={len(message)}")
            conn.sendall(message)
            self.logger.info(f"响应已发送")
            
            self.logger.info(f"LAS load/unload response sent, SeqID=0x{sequence_id:04x}, SampleID={sample_id}, LoadStatus={load_result.get('status') if load_result else 'N/A'}, UnloadStatus={unload_result.get('status') if unload_result else 'N/A'}")
            self.logger.log_las(f"Load/Unload response sent, SeqID=0x{sequence_id:04x}")
            
        except Exception as e:
            self.logger.error(f"Error handling LAS load/unload request: {str(e)}")
            self.logger.log_las(f"Error handling load/unload request: {str(e)}")
            
            # 1. 暂停当前机械动作，保留载具锁定状态
            self.logger.info("Step 1: Pausing current mechanical action, preserving carrier lock state")
    
    def _send_load_unload_error_response(self, conn, header, interface_position_index, status=2):
        """发送LOAD/UNLOAD错误响应
        
        Args:
            conn: 连接socket
            header: 请求消息头
            interface_position_index: 接口位置索引
            status: 错误状态码（默认2=Error: Lock Carrier in place）
        """
        try:
            # 获取仪器状态信息
            health_status = self.core.get_instrument_health()
            onboard_count = health_status.get('on_board_tube_count', 0)
            completed_count = health_status.get('completed_tube_count', 0)
            ready_to_load = self.core.get_ready_to_load()
            return_ready_count = self.core.get_return_ready_count()
            
            # 确定 Load 和 Unload 状态
            if interface_position_index == 0:
                load_status = status
                unload_status = 1
            else:
                load_status = 1
                unload_status = status
            
            body = struct.pack(
                '!B B B B B B H H B H',
                interface_position_index,
                0,  # load_sample_id_len = 0
                load_status,
                0,  # unload_sample_id_len = 0
                unload_status,
                0x00,  # Sample Status: No Tube Unloaded
                onboard_count,
                completed_count,
                ready_to_load,
                return_ready_count
            )
            
            # 构建完整消息
            message, sequence_id = self._build_message(
                self.MSG_TYPE_LOAD_UNLOAD_RESPONSE,
                body,
                return_sequence_id=header['sequence_id']
            )
            
            # 发送消息
            conn.sendall(message)
            
            self.logger.info(f"LAS load/unload error response sent, SeqID=0x{sequence_id:04x}, IP={interface_position_index}, Status={status}")
            self.logger.log_las(f"Load/Unload error response sent, SeqID=0x{sequence_id:04x}, Status={status}")
            
        except Exception as e:
            self.logger.error(f"Error sending load/unload error response: {str(e)}")
    
    # ========== 主动消息发送方法（供core模块调用） ==========
    
    def set_ui(self, ui):
        """设置UI引用
        
        Args:
            ui: UI实例
        """
        self.ui = ui
    
    def on_manual_operation_complete(self, request):
        """手动操作完成回调
        
        Args:
            request: 请求信息，包含type、interface_position、sample_id
        """
        interface_position = request['interface_position']
        
        self.logger.info(f"on_manual_operation_complete called for IP{interface_position}, pending_requests count: {len(self.pending_requests[interface_position])}")
        
        # 检查该接口位置是否有待处理请求
        if not self.pending_requests[interface_position]:
            self.logger.warning(f"No pending request for IP{interface_position}")
            return
        
        # 获取该接口位置的第一个待处理请求（FIFO）
        pending_request = self.pending_requests[interface_position].pop(0)
        conn = pending_request['conn']
        header = pending_request['header']
        body = pending_request['body']
        
        # 解析原始body
        offset = 0
        interface_position_index = body[offset]
        offset += 1
        
        carrier_occupancy = body[offset]
        offset += 1
        
        sample_id_len = body[offset]
        offset += 1
        
        original_sample_id = ''
        if sample_id_len > 0:
            original_sample_id = body[offset:offset+sample_id_len].decode('ascii')
            offset += sample_id_len
        
        tube_height = body[offset]
        offset += 1
        
        tube_diameter = body[offset]
        offset += 1
        
        elapsed_time = struct.unpack_from('!H', body, offset)[0]
        
        # 确定请求类型
        request_type = 'load' if interface_position_index == 0x00 else 'unload'
        
        # 根据请求类型处理样本ID
        if request_type == 'unload':
            new_sample_id = request['sample_id']
            new_sample_id_bytes = new_sample_id.encode('ascii')
            new_sample_id_len = len(new_sample_id_bytes)
            
            body = struct.pack(
                f'!BBB{new_sample_id_len}sBBH',
                interface_position_index,
                carrier_occupancy,
                new_sample_id_len,
                new_sample_id_bytes,
                tube_height,
                tube_diameter,
                elapsed_time
            )
            self.logger.info(f"UNLOAD请求：使用UI传递的样本ID: {new_sample_id}")
        else:
            self.logger.info(f"LOAD请求：使用原始请求中的样本ID: {original_sample_id}")
        
        # 在后台线程中等待并发送响应
        self.logger.info(f"{request_type.upper()}请求：手工操作完成，将在10秒后发送RESPONSE")
        threading.Thread(
            target=self._send_load_unload_response_after_delay,
            args=(conn, header, body, request_type),
            daemon=True
        ).start()
    
    def _send_load_unload_response_after_delay(self, conn, header, body, request_type):
        """在延迟后发送LOAD/UNLOAD响应（在后台线程中执行）
        
        Args:
            conn: 连接socket
            header: 消息头
            body: 消息体
            request_type: 请求类型('load'或'unload')
        """
        try:
            # 等待10秒
            self.logger.info(f"{request_type.upper()}请求：后台线程开始等待10秒...")
            time.sleep(10)
            self.logger.info(f"{request_type.upper()}请求：等待10秒完成，准备发送RESPONSE")
            
            # 检查连接是否仍然有效
            with self.connection_lock:
                if conn not in self.connections:
                    self.logger.warning(f"{request_type.upper()}请求：连接已断开，无法发送响应")
                    return
                
                try:
                    conn.setblocking(0)
                    import select
                    ready = select.select([conn], [], [], 0)
                    conn.setblocking(1)
                    
                    if ready[0]:
                        data = conn.recv(1, socket.MSG_PEEK)
                        if not data:
                            self.logger.warning(f"{request_type.upper()}请求：连接已关闭")
                            return
                except Exception as conn_err:
                    self.logger.warning(f"{request_type.upper()}请求：连接测试失败: {str(conn_err)}")
                    return
            
            self.logger.info(f"{request_type.upper()}请求：连接有效，开始处理请求")
            
            try:
                self._handle_load_unload_request(conn, header, body, manual_complete=True)
                self.logger.info(f"{request_type.upper()}请求：_handle_load_unload_request执行完成")
            except Exception as e:
                self.logger.error(f"{request_type.upper()}请求：_handle_load_unload_request执行失败: {str(e)}")
                import traceback
                self.logger.error(f"Traceback: {traceback.format_exc()}")
            
            self.logger.info(f"{request_type.upper()}请求：响应发送完成")
        except Exception as e:
            self.logger.error(f"Error sending delayed load/unload response: {str(e)}")
            import traceback
            self.logger.error(f"Traceback: {traceback.format_exc()}")
    
    def _start_pending_request_timeout_checker(self):
        """启动pending请求超时检查线程"""
        if self.timeout_check_thread is None or not self.timeout_check_thread.is_alive():
            self.timeout_check_thread = threading.Thread(
                target=self._check_pending_request_timeout_loop,
                daemon=True
            )
            self.timeout_check_thread.start()
            self.logger.info("Pending request timeout checker started")
    
    def _check_pending_request_timeout_loop(self):
        """检查pending请求超时的循环"""
        while self.is_running:
            try:
                self._check_pending_request_timeout()
                time.sleep(self.timeout_check_interval)
            except Exception as e:
                self.logger.error(f"Error in pending request timeout check: {str(e)}")
    
    def _check_pending_request_timeout(self):
        """检查并处理超时的pending请求"""
        current_time = time.time()
        
        for ip in [0, 1]:
            for request in self.pending_requests[ip][:]:
                if current_time - request.get('timestamp', 0) > self.request_timeout:
                    self.logger.warning(f"Pending request timeout for IP{ip}, SeqID=0x{request['header']['sequence_id']:04x}")
                    try:
                        conn = request['conn']
                        header = request['header']
                        body = request['body']
                        interface_position_index = body[0]
                        
                        self._send_load_unload_error_response(
                            conn, header, interface_position_index,
                            status=6  # Skipped
                        )
                        
                        self.pending_requests[ip].remove(request)
                        self.logger.info(f"Removed timed out request for IP{ip}")
                    except Exception as e:
                        self.logger.error(f"Error handling timed out request: {str(e)}")
    
    def manual_eject_sample(self, sample_id, interface_position=0):
        """手动弹出样本并通知LAS

        Args:
            sample_id: 要弹出的样本ID
            interface_position: 接口位置（默认为IP0）

        Returns:
            bool: 是否成功
        """
        success = False
        try:
            # 1. 查询核心模块中的样本信息
            sample_info = self.core.get_sample_info(sample_id)
            if sample_info is None:
                self.logger.error(f"Sample {sample_id} not found in core module samples")
                return False

            # 2. 更新样本状态为 "ejected"
            with self.core.sample_lock:
                if sample_id in self.core.samples:
                    self.core.samples[sample_id]['statusII'] = self.core.samples[sample_id]['status']
                    self.core.samples[sample_id]['status'] = 'ejected'
                    self.logger.info(f"Updated sample {sample_id} status to 'ejected'")
                else:
                    self.logger.error(f"Sample {sample_id} disappeared during status update")
                    return False

            # 3. 记录已移除的标本并发送通知
            with self.removed_samples_lock:
                if sample_id not in self.removed_samples:
                    self.removed_samples.append(sample_id)
                    self.logger.info(f"Sample {sample_id} added to removed samples list")

            # 发送 Onboard Sample Info 消息通知 LAS 标本已被移除
            notification_success = self.send_onboard_sample_info_message(include_removed=True, track_message=True)
            if notification_success:
                self.logger.info(f"Sent Onboard Sample Info notification with removed sample {sample_id}")
            else:
                self.logger.warning(f"Failed to send Onboard Sample Info notification for removed sample {sample_id}")

            # 4. 如果通知发送成功，执行更新核心样本状态
            if notification_success:
                success = self.core.manual_eject_sample(sample_id)
                if not success:
                    self.logger.error(f"Failed to manually eject sample {sample_id}: Sample not found or already completed")
            else:
                self.logger.warning(f"Failed to send notification for sample {sample_id}, skipping core status update")
                success = False

            return success
        except Exception as e:
            self.logger.error(f"Error in manual_eject_sample: {str(e)}")
            self.logger.log_las(f"Error in manual eject: {str(e)}")
            return False
    
    def send_transfer_status_response(self, interface_position_index=0, ready_to_load=0, return_ready_count=0):
        """发送传输状态响应消息
        
        Args:
            interface_position_index: 接口位置索引
            ready_to_load: 准备装载数量
            return_ready_count: 返回准备数量
        """
        try:
            if self.conversation_status != self.CONVERSATION_STATUS_CONNECTED:
                self.logger.warning(f"Cannot send transfer status response in {self.conversation_status} state")
                return False
            
            body = struct.pack(
                '!BBH',
                interface_position_index,
                ready_to_load,
                return_ready_count
            )
            
            with self.connection_lock:
                for conn in self.connections:
                    message, sequence_id = self._build_message(
                        self.MSG_TYPE_TRANSFER_STATUS_RESPONSE,
                        body
                    )
                    
                    message_hex = binascii.hexlify(message).decode('ascii')
                    extra_info = {
                        'sequence_id': f"0x{sequence_id:04x}",
                        'interface_position_index': interface_position_index,
                        'ready_to_load': ready_to_load,
                        'return_ready_count': return_ready_count
                    }
                    self.logger.log_las_raw('SENT', message_hex, extra_info)
                    conn.sendall(message)
                    
                    self.logger.info(f"LAS transfer status response sent, SeqID=0x{sequence_id:04x}, ReadyToLoad={ready_to_load}, ReturnReady={return_ready_count}")
                    self.logger.log_las(f"Transfer status response sent, SeqID=0x{sequence_id:04x}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error sending transfer status response: {str(e)}")
            self.logger.log_las(f"Error sending transfer status response: {str(e)}")
            return False
    
    def send_instrument_health_response(self):
        """发送仪器健康响应消息"""
        try:
            if self.conversation_status != self.CONVERSATION_STATUS_CONNECTED:
                self.logger.warning(f"Cannot send instrument health response in {self.conversation_status} state")
                return False
            
            health_status = self.core.get_instrument_health()
            
            body = struct.pack(
                '!BBBB B',
                health_status['automation_interface_status'],
                health_status['instrument_process_status'],
                0,
                health_status['lis_connection_status'],
                health_status['interface_positions']
            )
            
            for i in range(health_status['interface_positions']):
                remote_status = health_status['remote_control_status'][i] if i < len(health_status['remote_control_status']) else 1
                lock_ownership = health_status['lock_ownership'][i] if i < len(health_status['lock_ownership']) else 2
                body += struct.pack('!BB', remote_status, lock_ownership)
            
            body += struct.pack(
                '!HHHH',
                health_status['processing_backlog'],
                health_status['sample_acquisition_delay'],
                health_status['on_board_tube_count'],
                health_status['completed_tube_count']
            )
            
            with self.connection_lock:
                for conn in self.connections:
                    message, sequence_id = self._build_message(
                        self.MSG_TYPE_INSTRUMENT_HEALTH_RESPONSE,
                        body
                    )
                    
                    message_hex = binascii.hexlify(message).decode('ascii')
                    extra_info = {
                        'sequence_id': f"0x{sequence_id:04x}",
                        'automation_interface_status': f"0x{health_status['automation_interface_status']:04x}",
                        'instrument_process_status': f"0x{health_status['instrument_process_status']:04x}",
                        'lis_connection_status': f"0x{health_status['lis_connection_status']:04x}",
                        'interface_positions': f"0x{health_status['interface_positions']:04x}",
                        'on_board_tube_count': health_status['on_board_tube_count'],
                        'completed_tube_count': health_status['completed_tube_count']
                    }
                    self.logger.log_las_raw('SENT', message_hex, extra_info)
                    conn.sendall(message)
                    
                    self.logger.info(f"LAS instrument health response sent, SeqID=0x{sequence_id:04x}")
                    self.logger.log_las(f"Instrument health response sent, SeqID=0x{sequence_id:04x}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error sending instrument health response: {str(e)}")
            self.logger.log_las(f"Error sending instrument health response: {str(e)}")
            return False
    
    def send_test_inventory_response(self):
        """发送测试库存响应消息"""
        try:
            if self.conversation_status != self.CONVERSATION_STATUS_CONNECTED:
                self.logger.warning(f"Cannot send test inventory response in {self.conversation_status} state")
                return False
            
            test_inventory = self.core.get_test_inventory()
            tests = test_inventory['tests']
            test_count = len(tests)
            
            body = struct.pack('!H', test_count)
            
            for test in tests:
                test_name = test['name'].encode('ascii')
                body += struct.pack(f'!B {len(test_name)}s HH',
                                  len(test_name),
                                  test_name,
                                  test['count'],
                                  test['status'])
            
            with self.connection_lock:
                for conn in self.connections:
                    message, sequence_id = self._build_message(
                        self.MSG_TYPE_TEST_INVENTORY_RESPONSE,
                        body
                    )
                    
                    message_hex = binascii.hexlify(message).decode('ascii')
                    extra_info = {
                        'sequence_id': f"0x{sequence_id:04x}"
                    }
                    self.logger.log_las_raw('SENT', message_hex, extra_info)
                    conn.sendall(message)
                    
                    self.logger.info(f"LAS test inventory response sent, SeqID=0x{sequence_id:04x}, Tests={test_count}")
                    self.logger.log_las(f"Test inventory response sent, SeqID=0x{sequence_id:04x}, Tests={test_count}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error sending test inventory response: {str(e)}")
            self.logger.log_las(f"Error sending test inventory response: {str(e)}")
            return False
    
    def send_consumable_inventory_response(self):
        """发送耗材库存响应消息"""
        try:
            if self.conversation_status != self.CONVERSATION_STATUS_CONNECTED:
                self.logger.warning(f"Cannot send consumable inventory response in {self.conversation_status} state")
                return False
            
            consumable_inventory = self.core.get_consumable_inventory()
            modules = consumable_inventory['modules']
            module_count = len(modules)
            
            body = struct.pack('!B', module_count)
            
            for module in modules:
                module_id = module['id'].encode('ascii')
                consumables = module['consumables']
                consumable_count = len(consumables)
                
                body += struct.pack(f'!B {len(module_id)}s B',
                                  len(module_id),
                                  module_id,
                                  consumable_count)
                
                for consumable in consumables:
                    body += struct.pack('!BB',
                                      consumable['id'],
                                      consumable['status'])
            
            with self.connection_lock:
                for conn in self.connections:
                    message, sequence_id = self._build_message(
                        self.MSG_TYPE_CONSUMABLE_INVENTORY_RESPONSE,
                        body
                    )
                    
                    message_hex = binascii.hexlify(message).decode('ascii')
                    extra_info = {
                        'sequence_id': f"0x{sequence_id:04x}"
                    }
                    self.logger.log_las_raw('SENT', message_hex, extra_info)
                    conn.sendall(message)
                    
                    self.logger.info(f"LAS consumable inventory response sent, SeqID=0x{sequence_id:04x}, Modules={module_count}")
                    self.logger.log_las(f"Consumable inventory response sent, SeqID=0x{sequence_id:04x}, Modules={module_count}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error sending consumable inventory response: {str(e)}")
            self.logger.log_las(f"Error sending consumable inventory response: {str(e)}")
            return False
