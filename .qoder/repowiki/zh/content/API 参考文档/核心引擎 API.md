# 核心引擎 API

<cite>
**本文档引用的文件**
- [core/core.py](file://core/core.py)
- [core/status_mixin.py](file://core/status_mixin.py)
- [core/inventory_mixin.py](file://core/inventory_mixin.py)
- [core/queue_mixin.py](file://core/queue_mixin.py)
- [core/workflow_mixin.py](file://core/workflow_mixin.py)
- [core/models.py](file://core/models.py)
- [core/constants.py](file://core/constants.py)
- [core/repository.py](file://core/repository.py)
- [exceptions.py](file://exceptions.py)
- [README.md](file://README.md)
- [tests/test_core_queue.py](file://tests/test_core_queue.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考量](#性能考量)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介
本文件面向二次开发者，系统性梳理 AtellicaSimulator 核心引擎 API，聚焦 AtellicaCore 类及其 mixin 组件（状态管理、库存管理、队列管理、工作流处理）的公共接口。文档覆盖：
- 类与 mixin 的职责划分与协作关系
- 方法签名、参数类型、返回值、异常处理
- 数据模型字段定义、验证规则与业务约束
- 线程安全与并发控制策略
- 关键流程的时序与状态流转图
- 面向设备状态控制、样本生命周期管理、数据持久化的二次开发指南

## 项目结构
核心模块采用 mixin 模式将功能解耦，AtellicaCore 通过多重继承聚合各 mixin 的能力，配合 models、constants、repository 提供数据与常量支撑。

```mermaid
graph TB
subgraph "核心模块"
Core["AtellicaCore<br/>核心引擎"]
SM["StatusMixin<br/>状态管理"]
IM["InventoryMixin<br/>库存管理"]
QM["QueueMixin<br/>队列管理"]
WM["WorkflowMixin<br/>工作流处理"]
Models["models.py<br/>数据模型"]
Consts["constants.py<br/>常量枚举"]
Repo["repository.py<br/>SQLite仓库"]
end
Core --> SM
Core --> IM
Core --> QM
Core --> WM
Core --> Models
Core --> Consts
Core --> Repo
```

图表来源
- [core/core.py:31-110](file://core/core.py#L31-L110)
- [core/status_mixin.py:13-143](file://core/status_mixin.py#L13-L143)
- [core/inventory_mixin.py:8-192](file://core/inventory_mixin.py#L8-L192)
- [core/queue_mixin.py:10-198](file://core/queue_mixin.py#L10-L198)
- [core/workflow_mixin.py:12-442](file://core/workflow_mixin.py#L12-L442)
- [core/models.py:59-108](file://core/models.py#L59-L108)
- [core/constants.py:12-76](file://core/constants.py#L12-L76)
- [core/repository.py:17-265](file://core/repository.py#L17-L265)

章节来源
- [README.md:59-87](file://README.md#L59-L87)
- [core/core.py:31-110](file://core/core.py#L31-L110)

## 核心组件
- AtellicaCore：核心引擎，聚合状态、库存、队列、工作流能力，负责设备状态、样本生命周期、数据库持久化与线程协调。
- StatusMixin：设备健康状态、远程控制状态、装载/卸载命令状态计算。
- InventoryMixin：测试项目与耗材库存的增删改查与阈值联动。
- QueueMixin：装载队列的添加、跳过、清除、就绪状态查询与样本移除。
- WorkflowMixin：样本工作流的定时调度、LIS查询、结果生成、UNLOAD准备。
- models.py：数据模型与字典兼容混入，提供类型安全与向后兼容访问。
- constants.py：设备状态、命令状态、枚举常量。
- repository.py：SQLite 仓库封装，提供 on_board_samples 与 locked_carrier_info 的 CRUD。

章节来源
- [core/core.py:31-110](file://core/core.py#L31-L110)
- [core/status_mixin.py:13-143](file://core/status_mixin.py#L13-L143)
- [core/inventory_mixin.py:8-192](file://core/inventory_mixin.py#L8-L192)
- [core/queue_mixin.py:10-198](file://core/queue_mixin.py#L10-L198)
- [core/workflow_mixin.py:12-442](file://core/workflow_mixin.py#L12-L442)
- [core/models.py:14-108](file://core/models.py#L14-L108)
- [core/constants.py:12-76](file://core/constants.py#L12-L76)
- [core/repository.py:17-265](file://core/repository.py#L17-L265)

## 架构总览
AtellicaCore 通过 mixin 聚合能力，内部以线程锁保证并发安全，使用 SampleRepository 进行 SQLite 数据持久化。工作流采用单线程事件队列+定时器避免阻塞，LIS/LAS 通过回调与外部模块解耦。

```mermaid
sequenceDiagram
participant LAS as "LAS服务器"
participant Core as "AtellicaCore"
participant WM as "WorkflowMixin"
participant IM as "InventoryMixin"
participant Repo as "SampleRepository"
LAS->>Core : "装载/卸载请求"
Core->>Core : "process_load_unload(...)"
Core->>IM : "检查测试项目库存"
IM-->>Core : "有效测试列表"
Core->>WM : "_add_sample_to_workflow_queue(sample_id)"
WM->>WM : "_schedule_workflow_step(lis_query, 5s)"
WM->>WM : "_schedule_workflow_step(ready_for_unload, 60s)"
WM->>WM : "_schedule_workflow_step(generate_results, 120s)"
WM->>Repo : "insert_sample(...) / delete_sample(...)"
Core-->>LAS : "返回装载/卸载结果"
```

图表来源
- [core/core.py:503-666](file://core/core.py#L503-L666)
- [core/workflow_mixin.py:44-100](file://core/workflow_mixin.py#L44-L100)
- [core/workflow_mixin.py:409-442](file://core/workflow_mixin.py#L409-L442)
- [core/repository.py:142-201](file://core/repository.py#L142-L201)

## 详细组件分析

### AtellicaCore 类
- 继承关系：AtellicaCore(StatusMixin, InventoryMixin, QueueMixin, WorkflowMixin)
- 初始化要点：
  - 读取配置管理器中的核心参数（自动化接口状态、仪器处理状态、LIS连接状态、接口位置数、远程控制状态、锁所有权、积压、采样延迟、在管/完成计数等）
  - 初始化样本、待发结果、队列、锁定载体、工作流队列与定时器
  - 启动结果生成线程与工作流处理线程
  - 通过 SampleRepository 从数据库恢复样本与锁定状态
- 关键线程与锁：
  - status_lock、sample_lock、inventory_lock 保护共享状态
  - sample_workflow_lock、sample_workflow_event 控制工作流队列
  - sample_timers_lock 保护定时器映射
- 数据持久化：
  - on_board_samples 表：样本ID、装载时间
  - locked_carrier_info 表：接口位置、样本ID、载体占用状态

章节来源
- [core/core.py:34-110](file://core/core.py#L34-L110)
- [core/core.py:112-186](file://core/core.py#L112-L186)
- [core/repository.py:17-84](file://core/repository.py#L17-L84)

#### 公共接口概览
- set_lis_client(lis_client)
  - 功能：设置 LIS 客户端实例
  - 参数：lis_client（LISClient 实例）
  - 返回：无
  - 异常：无显式抛出
- set_las_server(las_server)
  - 功能：设置 LAS 服务器实例
  - 参数：las_server（LASServer 实例）
  - 返回：无
  - 异常：无显式抛出
- receive_sample(sample_id, tests, patient_info=None)
  - 功能：接收样本，校验测试项目，调度工作流步骤
  - 参数：
    - sample_id: str
    - tests: list[str]
    - patient_info: dict（可选）
  - 返回：bool（是否成功接收）
  - 异常：日志记录错误但不抛出异常
- get_sample_info(sample_id)
  - 功能：获取样本信息（深拷贝）
  - 参数：sample_id: str
  - 返回：dict 或 None
  - 异常：无
- get_all_samples()
  - 功能：获取所有样本信息（深拷贝）
  - 返回：dict
  - 异常：无
- manual_eject_sample(sample_id)
  - 功能：手动弹出样本（从内存与数据库移除）
  - 参数：sample_id: str
  - 返回：bool
  - 异常：无
- process_load_unload(interface_position_index, carrier_occupancy, sample_id, tube_height, tube_diameter, elapsed_time)
  - 功能：处理装载/卸载请求，返回装载/卸载结果与状态计数
  - 参数：
    - interface_position_index: int（0或1）
    - carrier_occupancy: int（枚举：EMPTY/OCCUPIED/WITH_TUBE）
    - sample_id: str
    - tube_height: int
    - tube_diameter: int
    - elapsed_time: float
  - 返回：tuple（load_result, unload_result, sample_status, onboard_count, completed_count, ready_to_load, return_ready_count）
  - 异常：内部捕获并记录，不向外抛出

章节来源
- [core/core.py:187-293](file://core/core.py#L187-L293)
- [core/core.py:294-433](file://core/core.py#L294-L433)
- [core/core.py:434-502](file://core/core.py#L434-L502)
- [core/core.py:503-666](file://core/core.py#L503-L666)

### 状态管理（StatusMixin）
- update_automation_interface_status(status)
  - 功能：更新自动化接口状态，触发 LAS 健康状态响应
  - 参数：status: int（枚举值）
  - 返回：无
- update_instrument_process_status(status)
  - 功能：更新仪器处理状态
  - 参数：status: int
  - 返回：无
- update_lis_connection_status(status)
  - 功能：更新 LIS 连接状态，触发 LAS 健康状态响应
  - 参数：status: int
  - 返回：无
- update_remote_control_status(ip_index, status)
  - 功能：更新远程控制状态（IP0/IP1）
  - 参数：ip_index: int（0或1），status: int
  - 返回：无
- update_lock_ownership(ip_index, ownership)
  - 功能：更新锁所有权
  - 参数：ip_index: int，ownership: int
  - 返回：无
- get_load_unload_command_status(interface_positions)
  - 功能：根据设备状态与远程控制状态计算装载/卸载命令状态
  - 参数：interface_positions: int
  - 返回：int（命令状态码）
- get_instrument_health()
  - 功能：获取仪器健康状态快照
  - 返回：InstrumentHealth（dataclass）
- get_status_summary()
  - 功能：获取关键状态摘要
  - 返回：dict

章节来源
- [core/status_mixin.py:16-143](file://core/status_mixin.py#L16-L143)

### 库存管理（InventoryMixin）
- update_test_inventory(test_name, count=None, status=None)
  - 功能：更新测试项目库存与状态（自动根据阈值调整状态）
  - 参数：test_name: str，count: int（可选），status: int（可选）
  - 返回：bool
- add_test_inventory(test_name, count, status)
  - 功能：添加测试项目
  - 参数：test_name: str，count: int，status: int
  - 返回：bool
- delete_test_inventory(test_name)
  - 功能：删除测试项目
  - 参数：test_name: str
  - 返回：bool
- get_test_inventory()
  - 功能：获取测试项目库存副本
  - 返回：dict
- update_consumable_inventory(module_id, consumable_id, status)
  - 功能：更新耗材状态
  - 参数：module_id: str，consumable_id: str，status: int
  - 返回：bool
- add_consumable_inventory(module_id, consumable_id, status)
  - 功能：添加耗材或模块
  - 参数：module_id: str，consumable_id: str，status: int
  - 返回：bool
- delete_consumable_inventory(module_id, consumable_id)
  - 功能：删除耗材，必要时删除空模块
  - 参数：module_id: str，consumable_id: str
  - 返回：bool
- get_consumable_inventory()
  - 功能：获取耗材库存副本
  - 返回：dict

章节来源
- [core/inventory_mixin.py:11-192](file://core/inventory_mixin.py#L11-L192)

### 队列管理（QueueMixin）
- add_to_queue(interface_position_index, carrier_occupancy, sample_id, sample_priority, tube_height, tube_diameter)
  - 功能：添加样本到队列，设置就绪装载
  - 参数：见方法签名
  - 返回：bool
- skip_from_queue(interface_position_index, carrier_occupancy, sample_id, in_queue)
  - 功能：从队列中跳过样本
  - 参数：见方法签名
  - 返回：bool
- clear_queue(interface_position_index)
  - 功能：清除队列（若载体未锁定）
  - 参数：interface_position_index: int
  - 返回：bool
- get_queue_info(interface_position_index)
  - 功能：获取队列信息副本
  - 参数：interface_position_index: int
  - 返回：list
- remove_sample_from_queue(sample_id, interface_position_index=None)
  - 功能：从指定或全部队列删除样本（避免死锁，调用方需持有锁）
  - 参数：见方法签名
  - 返回：bool
- get_ready_to_load(interface_position_index=None)
  - 功能：获取就绪装载状态（0/1）
  - 参数：interface_position_index: int（可选）
  - 返回：int
- get_return_ready_count()
  - 功能：获取可返回样本数量
  - 返回：int
- get_next_sample_to_unload()
  - 功能：获取下一个可卸载样本ID
  - 返回：str

章节来源
- [core/queue_mixin.py:13-198](file://core/queue_mixin.py#L13-L198)

### 工作流处理（WorkflowMixin）
- 内部线程与事件：
  - _process_sample_workflow_loop：单线程处理队列中的样本工作流
  - sample_workflow_event：工作流队列事件
  - sample_timers：定时器映射，避免重复调度
- 关键方法：
  - _add_sample_to_workflow_queue(sample_id)
  - _schedule_workflow_step(sample_id, step_name, delay_seconds, step_func)
  - _cancel_sample_timers(sample_id)
  - _workflow_step_lis_query(sample_id)
  - _workflow_step_generate_results(sample_id, valid_tests, invalid_tests)
  - _workflow_step_ready_for_unload(sample_id)
  - _process_sample_workflow(sample_id)

章节来源
- [core/workflow_mixin.py:15-100](file://core/workflow_mixin.py#L15-L100)
- [core/workflow_mixin.py:114-265](file://core/workflow_mixin.py#L114-L265)
- [core/workflow_mixin.py:266-354](file://core/workflow_mixin.py#L266-L354)
- [core/workflow_mixin.py:355-408](file://core/workflow_mixin.py#L355-L408)
- [core/workflow_mixin.py:409-442](file://core/workflow_mixin.py#L409-L442)

### 数据模型与常量
- DictMixin：提供字典兼容访问（__getitem__/__setitem__/get/items/keys/values/copy/to_dict/from_dict）
- 数据模型：
  - CarrierInfo：队列中的载体信息
  - LockedCarrier：锁定的载体信息
  - LoadUnloadResult：装载/卸载操作结果
  - InstrumentHealth：仪器健康状态
- 常量枚举：
  - AutomationInterfaceStatus、InstrumentProcessStatus、LISConnectionStatus
  - RemoteControlStatus、LockOwnership
  - LoadUnloadCommandStatus、SampleProcessingStatus、CarrierOccupancy、InventoryStatus

章节来源
- [core/models.py:14-108](file://core/models.py#L14-L108)
- [core/constants.py:12-76](file://core/constants.py#L12-L76)

### 数据持久化（SampleRepository）
- 表结构：
  - on_board_samples：sample_id（PK）、timestamp、load_time
  - locked_carrier_info：interface_positions（PK）、sample_id、carrier_occupancy
- 方法：
  - 初始化数据库与建表
  - load_all_samples/load_locked_carriers
  - insert_sample/delete_sample
  - save_locked_carrier/delete_locked_carrier

章节来源
- [core/repository.py:17-265](file://core/repository.py#L17-L265)

## 依赖关系分析

```mermaid
classDiagram
class AtellicaCore {
+set_lis_client(lis_client)
+set_las_server(las_server)
+receive_sample(sample_id, tests, patient_info)
+get_sample_info(sample_id)
+get_all_samples()
+manual_eject_sample(sample_id)
+process_load_unload(...)
}
class StatusMixin {
+update_automation_interface_status(status)
+update_instrument_process_status(status)
+update_lis_connection_status(status)
+update_remote_control_status(ip_index, status)
+update_lock_ownership(ip_index, ownership)
+get_load_unload_command_status(interface_positions)
+get_instrument_health()
+get_status_summary()
}
class InventoryMixin {
+update_test_inventory(name, count, status)
+add_test_inventory(name, count, status)
+delete_test_inventory(name)
+get_test_inventory()
+update_consumable_inventory(module_id, consumable_id, status)
+add_consumable_inventory(module_id, consumable_id, status)
+delete_consumable_inventory(module_id, consumable_id)
+get_consumable_inventory()
}
class QueueMixin {
+add_to_queue(...)
+skip_from_queue(...)
+clear_queue(index)
+get_queue_info(index)
+remove_sample_from_queue(sample_id, index)
+get_ready_to_load(index)
+get_return_ready_count()
+get_next_sample_to_unload()
}
class WorkflowMixin {
+_process_sample_workflow_loop()
+_add_sample_to_workflow_queue(sample_id)
+_schedule_workflow_step(sample_id, name, delay, func)
+_cancel_sample_timers(sample_id)
+_workflow_step_lis_query(sample_id)
+_workflow_step_generate_results(sample_id, valid, invalid)
+_workflow_step_ready_for_unload(sample_id)
+_process_sample_workflow(sample_id)
}
class SampleRepository {
+load_all_samples()
+load_locked_carriers()
+insert_sample(sample_id, load_time)
+delete_sample(sample_id)
+save_locked_carrier(pos, sample_id, occupancy)
+delete_locked_carrier(pos)
}
AtellicaCore --> StatusMixin
AtellicaCore --> InventoryMixin
AtellicaCore --> QueueMixin
AtellicaCore --> WorkflowMixin
AtellicaCore --> SampleRepository
```

图表来源
- [core/core.py:31-110](file://core/core.py#L31-L110)
- [core/status_mixin.py:13-143](file://core/status_mixin.py#L13-L143)
- [core/inventory_mixin.py:8-192](file://core/inventory_mixin.py#L8-L192)
- [core/queue_mixin.py:10-198](file://core/queue_mixin.py#L10-L198)
- [core/workflow_mixin.py:12-442](file://core/workflow_mixin.py#L12-L442)
- [core/repository.py:17-265](file://core/repository.py#L17-L265)

## 性能考量
- 线程与锁：
  - 使用多把锁隔离状态域（状态、样本、库存），降低锁竞争
  - 工作流采用单线程事件队列+定时器，避免为每个样本创建线程
- I/O 与数据库：
  - 每次数据库操作创建独立连接并在 finally 中关闭，保证线程安全
  - 初始化阶段从数据库恢复样本与锁定状态，避免丢失状态
- 调度与超时：
  - 使用定时器替代 sleep，避免阻塞线程
  - 装载/卸载请求超时与重复调度检查，防止资源泄漏

章节来源
- [core/core.py:82-103](file://core/core.py#L82-L103)
- [core/workflow_mixin.py:15-43](file://core/workflow_mixin.py#L15-L43)
- [core/repository.py:31-39](file://core/repository.py#L31-L39)

## 故障排查指南
- 数据库异常
  - DatabaseError、DatabaseInitError：数据库初始化或操作失败
  - 排查：确认 data/atellica.db 文件存在与权限；检查建表语句与连接参数
- 协议与通信异常
  - ProtocolError、MessageParseError、ChecksumError、HandshakeError、ConnectionTimeoutError、KeepAliveTimeoutError
  - 排查：检查 LAS/LIS 通信日志，确认端口开放与协议格式
- 样本生命周期异常
  - 手动弹出后仍显示在队列：确认 remove_sample_from_queue 的调用时机与锁持有
  - 结果重复发送：检查 generate_results 的重复调度与定时器清理
- 线程死锁
  - 避免在持有 sample_lock 的情况下调用 get_ready_to_load 导致死锁（源码中已规避）

章节来源
- [exceptions.py:10-64](file://exceptions.py#L10-L64)
- [core/repository.py:75-83](file://core/repository.py#L75-L83)
- [core/workflow_mixin.py:68-86](file://core/workflow_mixin.py#L68-L86)

## 结论
AtellicaCore 通过 mixin 模式实现了高内聚、低耦合的核心引擎，结合线程锁与定时器机制，提供了稳定可靠的设备状态控制、样本生命周期管理与数据持久化能力。开发者可在不破坏现有架构的前提下，基于这些公共接口进行二次开发与扩展。

## 附录

### 方法调用示例（路径参考）
- 接收样本并调度工作流
  - [core/core.py:294-374](file://core/core.py#L294-L374)
  - [core/workflow_mixin.py:409-442](file://core/workflow_mixin.py#L409-L442)
- 处理装载/卸载请求
  - [core/core.py:503-666](file://core/core.py#L503-L666)
  - [core/status_mixin.py:90-107](file://core/status_mixin.py#L90-L107)
- 队列管理与移除
  - [core/queue_mixin.py:109-152](file://core/queue_mixin.py#L109-L152)
  - [tests/test_core_queue.py:46-162](file://tests/test_core_queue.py#L46-L162)

### 数据模型字段定义与验证规则
- CarrierInfo
  - 字段：carrier_occupancy: int, sample_id: str, sample_priority: int, tube_height: int, tube_diameter: int
  - 验证：无显式校验，依赖调用方传参
- LockedCarrier
  - 字段：sample_id: str, carrier_occupancy: int
- LoadUnloadResult
  - 字段：sample_id: str, status: int
- InstrumentHealth
  - 字段：automation_interface_status, instrument_process_status, lis_connection_status, interface_positions, remote_control_status, lock_ownership, processing_backlog, sample_acquisition_delay, on_board_tube_count, completed_tube_count
  - 验证：状态枚举值范围校验（constants.py）

章节来源
- [core/models.py:59-108](file://core/models.py#L59-L108)
- [core/constants.py:12-76](file://core/constants.py#L12-L76)