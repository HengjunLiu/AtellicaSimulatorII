#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据模型 - 定义项目中使用的核心数据结构

使用 dataclass 替代散落各处的裸字典，提供类型安全和清晰的字段定义。
所有模型继承 DictMixin 以保持与现有字典访问方式的向后兼容。
"""

from dataclasses import dataclass, field, fields, asdict
from typing import Any, Dict, List, Optional


class DictMixin:
    """提供字典兼容访问的混入类，使 dataclass 可以像字典一样被访问。
    
    支持 obj['key']、obj.get('key', default)、'key' in obj 等字典操作，
    使得从字典迁移到 dataclass 时无需修改现有访问代码。
    """
    
    def __getitem__(self, key):
        try:
            return getattr(self, key)
        except AttributeError:
            raise KeyError(key)
    
    def __setitem__(self, key, value):
        setattr(self, key, value)
    
    def __contains__(self, key):
        return hasattr(self, key)
    
    def get(self, key, default=None):
        return getattr(self, key, default)
    
    def items(self):
        return asdict(self).items()
    
    def keys(self):
        return asdict(self).keys()
    
    def values(self):
        return asdict(self).values()
    
    def copy(self):
        return asdict(self)
    
    def to_dict(self):
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data):
        """从字典创建实例，自动过滤不属于该模型的键"""
        valid_keys = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered)


@dataclass
class CarrierInfo(DictMixin):
    """载体信息 - 队列中的载体数据
    
    用于 add_to_queue / skip_from_queue / clear_queue 等队列操作。
    """
    carrier_occupancy: int = 0
    sample_id: str = ''
    sample_priority: int = 0
    tube_height: int = 0
    tube_diameter: int = 0


@dataclass
class LockedCarrier(DictMixin):
    """锁定的载体信息
    
    当 carrier 正在执行 LOAD/UNLOAD 操作时，锁定该接口位置。
    """
    sample_id: str = ''
    carrier_occupancy: int = 0


@dataclass
class LoadUnloadResult(DictMixin):
    """装载/卸载操作结果
    
    process_load_unload 方法返回的操作结果。
    """
    sample_id: str = ''
    status: int = 0


@dataclass
class InstrumentHealth(DictMixin):
    """仪器健康状态
    
    get_instrument_health 方法返回的设备状态信息。
    """
    automation_interface_status: int = 1
    instrument_process_status: int = 1
    lis_connection_status: int = 1
    interface_positions: int = 2
    remote_control_status: List[int] = field(default_factory=lambda: [4, 5])
    lock_ownership: List[int] = field(default_factory=lambda: [2, 2])
    processing_backlog: int = 0
    sample_acquisition_delay: int = 0
    on_board_tube_count: int = 0
    completed_tube_count: int = 0
