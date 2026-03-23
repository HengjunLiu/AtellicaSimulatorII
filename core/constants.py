#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
核心常量和枚举 - 定义设备状态、命令状态等枚举值

使用 IntEnum 保持与整数的向后兼容（可直接参与比较、struct.pack 等操作）。
"""

from enum import IntEnum


class AutomationInterfaceStatus(IntEnum):
    """自动化接口状态"""
    GREEN = 1       # 正常
    RED = 3         # 故障
    CRITICAL = 4    # 严重故障


class InstrumentProcessStatus(IntEnum):
    """仪器处理状态"""
    GREEN = 1       # 正常
    YELLOW = 2      # 警告
    RED = 3         # 故障


class LISConnectionStatus(IntEnum):
    """LIS 连接状态"""
    CONNECTED = 1       # 已连接
    DISCONNECTED = 2    # 未连接


class RemoteControlStatus(IntEnum):
    """远程控制状态"""
    ONLINE = 1          # 在线
    EXCHANGE = 3        # 交换模式（允许 LOAD + UNLOAD）
    LOADING_ONLY = 4    # 仅允许装载
    UNLOADING_ONLY = 5  # 仅允许卸载


class LockOwnership(IntEnum):
    """锁所有权"""
    LOCKED_BY_INSTRUMENT = 1    # 被仪器锁定
    NOT_LOCKED = 2              # 未锁定


class LoadUnloadCommandStatus(IntEnum):
    """装载/卸载命令状态码"""
    SUCCESS = 1                         # 成功
    ERROR_LOCK_CARRIER = 2              # 错误：锁定 carrier
    ERROR_AUTOMATION_INTERFACE = 3      # 错误：自动化接口故障
    QUEUE_MISMATCH = 4                  # 队列不匹配
    INTERFACE_OFFLINE = 5               # 接口位置离线
    SKIPPED = 6                         # 跳过
    INSTRUMENT_SKIPPED = 7              # 仪器跳过装载
    ERROR = 8                           # 通用错误


class SampleProcessingStatus(IntEnum):
    """样本处理状态"""
    NO_TUBE_UNLOADED = 0x00             # 无试管卸载
    PROCESSED_SUCCESSFULLY = 0x01       # 处理成功


class CarrierOccupancy(IntEnum):
    """Carrier 占用状态"""
    EMPTY = 1           # 空
    OCCUPIED = 2        # 占用
    WITH_TUBE = 3       # 有试管


class InventoryStatus(IntEnum):
    """库存状态（测试项目和耗材通用）"""
    GREEN = 1       # 充足
    YELLOW = 2      # 不足
    RED = 3         # 耗尽
