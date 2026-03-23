# AtellicaCore 核心引擎

<cite>
**本文档引用的文件**
- [core/core.py](file://core/core.py)
- [core/__init__.py](file://core/__init__.py)
- [core/constants.py](file://core/constants.py)
- [core/models.py](file://core/models.py)
- [core/repository.py](file://core/repository.py)
- [core/status_mixin.py](file://core/status_mixin.py)
- [core/inventory_mixin.py](file://core/inventory_mixin.py)
- [core/queue_mixin.py](file://core/queue_mixin.py)
- [core/workflow_mixin.py](file://core/workflow_mixin.py)
- [config/config.py](file://config/config.py)
- [exceptions.py](file://exceptions.py)
- [main.py](file://main.py)
- [README.md](file://README.md)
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
AtellicaCore 是西门子 Atellica Solution 检验设备的模拟器核心引擎，负责设备状态管理、样本生命周期处理、队列管理、工作流调度以及与 LAS/LIS 的集成。它采用 mixin 模式将功能模块化组织，通过状态混入、库存混入、队列混入、工作流混入等能力，将复杂逻辑拆分为高内聚、低耦合的组件，提升可维护性和可扩展性。

## 项目结构
该项目采用模块化分层设计：
- core：核心引擎与 mixin 模块
- config：配置管理
- las：LAS 通信模块（uRAP 协议）
- lis：LIS 通信模块（ASTM 协议）
- ui：图形用户界面
- logger：日志模块
- tests：测试模块

```mermaid
graph TB
subgraph "核心层"
CORE["AtellicaCore<br/>核心引擎"]
STATUS["StatusMixin<br/>状态管理"]
INVENTORY["InventoryMixin<br/>库存管理"]
QUEUE["QueueMixin<br/>队列管理"]
WORKFLOW["WorkflowMixin<br/>工作流处理"]
end
subgraph "基础设施"
REPO["SampleRepository<br/>SQLite仓库"]
CONST["constants.py<br/>枚举与常量"]
MODELS["models.py<br/>数据模型"]
CONFIG["ConfigManager<br/>配置管理"]
EXC["exceptions.py<br/>异常体系"]
end
subgraph "外部接口"
LAS["LASServer<br/>LAS服务器"]
LIS["LISClient<br/>LIS客户端"]
UI["AtellicaUI<br/>用户界面"]
end
CORE --> STATUS
CORE --> INVENTORY
CORE --> QUEUE
CORE --> WORKFLOW
CORE --> REPO
CORE --> CONST
CORE --> MODELS
CORE --> CONFIG
CORE --> EXC
LAS --> CORE
LIS --> CORE
UI --> CORE
```

图表来源
- [core/core.py:31-110](file://core/core.py#L31-L110)
- [core/status_mixin.py:13-143](file://core/status_mixin.py#L13-L143)
- [core/inventory_mixin.py:8-192](file://core/inventory_mixin.py#L8-L192)
- [core/queue_mixin.py:10-198](file://core/queue_mixin.py#L10-L198)
- [core/workflow_mixin.py:12-442](file://core/workflow_mixin.py#L12-L442)
- [core/repository.py:17-265](file://core/repository.py#L17-L265)
- [config/config.py:11-254](file://config/config.py#L11-L254)
- [exceptions.py:10-64](file://exceptions.py#L10-L64)

章节来源
- [README.md:59-87](file://README.md#L59-L87)
- [main.py:19-98](file://main.py#L19-L98)

## 核心组件
AtellicaCore 通过 mixin 模式将功能拆分为四个核心混入类：
- StatusMixin：设备健康状态、自动化接口状态、远程控制状态等
- InventoryMixin：测试项目库存与耗材库存管理
- QueueMixin：样本装载队列、就绪状态、卸载查询
- WorkflowMixin：样本工作流调度、LIS 查询、结果生成、UNLOAD 准备

此外，核心还包含：
- 数据模型与枚举：InstrumentHealth、LockedCarrier、LoadUnloadResult 等
- SQLite 仓库：SampleRepository，封装 on_board_samples 与 locked_carrier_info 表
- 线程与锁：状态锁、样本锁、库存锁、工作流锁与事件
- 初始化与数据库恢复：从数据库加载样本与锁定状态

章节来源
- [core/core.py:31-110](file://core/core.py#L31-L110)
- [core/models.py:59-108](file://core/models.py#L59-L108)
- [core/repository.py:17-265](file://core/repository.py#L17-L265)

## 架构总览
AtellicaCore 作为核心引擎，向上为 LAS/LIS/UI 提供统一接口，向下封装状态、库存、队列、工作流与数据库访问。初始化流程如下：

```mermaid
sequenceDiagram
participant Main as "main.py"
participant Config as "ConfigManager"
participant Logger as "Logger"
participant Core as "AtellicaCore"
participant Repo as "SampleRepository"
participant LAS as "LASServer"
participant LIS as "LISClient"
Main->>Config : 初始化配置管理器
Main->>Logger : 初始化日志管理器
Main->>Core : 初始化核心引擎(注入Config, Logger)
Core->>Repo : 初始化仓库并创建表
Core->>Repo : 从数据库加载样本与锁定状态
Main->>LAS : 初始化LAS服务器(注入Config, Logger, Core)
Main->>LIS : 初始化LIS客户端(注入Config, Logger, Core)
Core->>LAS : set_las_server()
Core->>LIS : set_lis_client()
Main->>Main : 启动LAS/LIS服务或UI
```

图表来源
- [main.py:39-55](file://main.py#L39-L55)
- [core/core.py:34-110](file://core/core.py#L34-L110)
- [core/repository.py:40-84](file://core/repository.py#L40-L84)

## 详细组件分析

### AtellicaCore 类与 mixin 架构
AtellicaCore 通过多重继承组合四个 mixin，形成“核心 + 能力”的模块化设计。每个 mixin 负责单一职责，避免了单体类的复杂性。

```mermaid
classDiagram
class AtellicaCore {
+config_manager
+logger
+lis_client
+las_server
+automation_interface_status
+instrument_process_status
+lis_connection_status
+interface_positions
+remote_control_status
+lock_ownership
+processing_backlog
+sample_acquisition_delay
+on_board_tube_count
+completed_tube_count
+samples
+pending_results
+queues
+locked_carriers
+ready_to_load
+return_ready_count
+status_lock
+sample_lock
+inventory_lock
+sample_workflow_queue
+sample_workflow_lock
+sample_workflow_event
+sample_workflow_thread
+sample_timers
+sample_timers_lock
+result_thread
+repo
+_initialize_from_database()
+set_lis_client()
+set_las_server()
+receive_sample()
+manual_eject_sample()
+process_load_unload()
+get_all_samples()
+get_sample_info()
+register_result_callback()
}
class StatusMixin {
+update_automation_interface_status()
+update_instrument_process_status()
+update_lis_connection_status()
+update_remote_control_status()
+update_lock_ownership()
+get_load_unload_command_status()
+get_instrument_health()
+get_status_summary()
}
class InventoryMixin {
+update_test_inventory()
+add_test_inventory()
+delete_test_inventory()
+get_test_inventory()
+update_consumable_inventory()
+add_consumable_inventory()
+delete_consumable_inventory()
+get_consumable_inventory()
}
class QueueMixin {
+add_to_queue()
+skip_from_queue()
+clear_queue()
+get_queue_info()
+remove_sample_from_queue()
+get_ready_to_load()
+get_return_ready_count()
+get_next_sample_to_unload()
}
class WorkflowMixin {
+_process_sample_workflow_loop()
+_add_sample_to_workflow_queue()
+_schedule_workflow_step()
+_cancel_sample_timers()
+_workflow_step_lis_query()
+_workflow_step_generate_results()
+_workflow_step_ready_for_unload()
+_process_sample_workflow()
}
AtellicaCore --> StatusMixin
AtellicaCore --> InventoryMixin
AtellicaCore --> QueueMixin
AtellicaCore --> WorkflowMixin
```

图表来源
- [core/core.py:31-667](file://core/core.py#L31-L667)
- [core/status_mixin.py:13-143](file://core/status_mixin.py#L13-L143)
- [core/inventory_mixin.py:8-192](file://core/inventory_mixin.py#L8-L192)
- [core/queue_mixin.py:10-198](file://core/queue_mixin.py#L10-L198)
- [core/workflow_mixin.py:12-442](file://core/workflow_mixin.py#L12-L442)

章节来源
- [core/core.py:31-110](file://core/core.py#L31-L110)

### 初始化流程与数据库集成
AtellicaCore 在构造函数中完成以下关键初始化：
- 读取配置管理器中的核心参数（自动化接口状态、仪器处理状态、LIS 连接状态、接口位置、远程控制状态、锁所有权等）
- 初始化测试项目与耗材库存副本
- 初始化样本容器、队列、锁定载体、就绪装载标志
- 创建并启动样本工作流线程与结果生成线程
- 初始化 SQLite 仓库并从数据库恢复样本与锁定状态

```mermaid
flowchart TD
Start(["初始化开始"]) --> LoadConfig["读取配置参数"]
LoadConfig --> InitLocks["初始化状态锁/样本锁/库存锁"]
InitLocks --> InitThreads["启动工作流线程与结果线程"]
InitThreads --> InitRepo["初始化仓库并创建表"]
InitRepo --> LoadSamples["从数据库加载样本记录"]
LoadSamples --> LoadLocks["从数据库加载锁定载体"]
LoadLocks --> Done(["初始化完成"])
```

图表来源
- [core/core.py:34-110](file://core/core.py#L34-L110)
- [core/repository.py:40-84](file://core/repository.py#L40-L84)
- [core/core.py:112-186](file://core/core.py#L112-L186)

章节来源
- [core/core.py:34-110](file://core/core.py#L34-L110)
- [core/repository.py:40-84](file://core/repository.py#L40-L84)

### 线程安全设计与锁策略
- 状态锁（status_lock）：保护设备状态与计数器（在管、完成、可返回）的读写一致性
- 样本锁（sample_lock）：保护 samples、pending_results、队列与锁定载体的并发访问
- 库存锁（inventory_lock）：保护测试项目与耗材库存的并发更新
- 工作流锁（sample_workflow_lock）与事件（sample_workflow_event）：串行化工作流处理，避免为每个样本创建线程
- 定时器锁（sample_timers_lock）：保护定时器字典的并发访问与取消

章节来源
- [core/core.py:82-98](file://core/core.py#L82-L98)
- [core/workflow_mixin.py:15-43](file://core/workflow_mixin.py#L15-L43)

### 核心状态变量与含义
- 自动化接口状态：指示自动化接口健康等级（正常/故障/严重故障）
- 仪器处理状态：指示仪器处理状态（正常/警告/故障）
- LIS 连接状态：指示 LIS 连接状态（已连接/未连接）
- 接口位置：接口数量（IP0/IP1）
- 远程控制状态：每个接口的远程控制模式（在线/交换/仅装载/仅卸载）
- 锁所有权：每个接口的锁状态（被仪器锁定/未锁定）
- 处理积压：处理积压计数
- 样本采集延迟：样本采集延迟
- 在管试管数量：当前在管试管数
- 已完成试管数量：已完成试管数

章节来源
- [core/core.py:46-55](file://core/core.py#L46-L55)
- [core/status_mixin.py:16-88](file://core/status_mixin.py#L16-L88)

### API 使用示例与调用说明

#### 接收样本（LIS 工单）
- 方法：receive_sample(sample_id, tests, patient_info=None)
- 参数：
  - sample_id：样本 ID
  - tests：测试项目列表
  - patient_info：患者信息（可选）
- 返回：是否成功接收
- 作用：校验测试项目、创建/更新样本、计算结果生成时间并加入待生成队列

章节来源
- [core/core.py:294-374](file://core/core.py#L294-L374)

#### 手动弹出样本
- 方法：manual_eject_sample(sample_id)
- 参数：sample_id
- 返回：是否成功弹出
- 作用：减少计数器、从内存与数据库移除样本

章节来源
- [core/core.py:387-424](file://core/core.py#L387-L424)

#### 装载/卸载处理
- 方法：process_load_unload(interface_position_index, carrier_occupancy, sample_id, tube_height, tube_diameter, elapsed_time)
- 参数：
  - interface_position_index：接口位置索引（0/1）
  - carrier_occupancy：载体占用类型（空/占用/有试管）
  - sample_id：样本 ID
  - tube_height/tube_diameter：试管尺寸
  - elapsed_time：经过时间
- 返回：装载结果、卸载结果、样本状态、在管/完成/就绪计数
- 作用：根据远程控制状态与自动化接口状态执行装载/卸载，更新锁定载体与数据库

章节来源
- [core/core.py:503-667](file://core/core.py#L503-L667)

#### 注册结果回调
- 方法：register_result_callback(callback)
- 参数：回调函数（接收 sample_id 与 results）
- 作用：结果生成完成后回调通知 LIS

章节来源
- [core/core.py:286-293](file://core/core.py#L286-L293)

#### 获取样本信息
- 方法：get_sample_info(sample_id)
- 返回：样本信息字典或 None
- 作用：线程安全地获取样本状态

章节来源
- [core/core.py:375-386](file://core/core.py#L375-L386)

#### 获取所有样本
- 方法：get_all_samples()
- 返回：样本副本
- 作用：线程安全地导出全部样本

章节来源
- [core/core.py:425-433](file://core/core.py#L425-L433)

## 依赖关系分析
- AtellicaCore 依赖：
  - StatusMixin：设备状态与命令状态判定
  - InventoryMixin：测试项目与耗材库存
  - QueueMixin：队列与就绪状态
  - WorkflowMixin：工作流与定时器
  - SampleRepository：数据库持久化
  - constants/models：枚举与数据模型
  - ConfigManager：配置参数
  - Logger：日志记录
  - 异常体系：DatabaseError/DatabaseInitError 等

```mermaid
graph LR
Core["AtellicaCore"] --> SM["StatusMixin"]
Core --> IM["InventoryMixin"]
Core --> QM["QueueMixin"]
Core --> WM["WorkflowMixin"]
Core --> Repo["SampleRepository"]
Core --> Const["constants.py"]
Core --> Models["models.py"]
Core --> Config["ConfigManager"]
Core --> Logger["Logger"]
Core --> Ex["exceptions.py"]
```

图表来源
- [core/core.py:19-28](file://core/core.py#L19-L28)
- [core/status_mixin.py:8-10](file://core/status_mixin.py#L8-L10)
- [core/inventory_mixin.py:1-5](file://core/inventory_mixin.py#L1-L5)
- [core/queue_mixin.py:7-7](file://core/queue_mixin.py#L7-L7)
- [core/workflow_mixin.py:7-9](file://core/workflow_mixin.py#L7-L9)
- [core/repository.py:14-14](file://core/repository.py#L14-L14)
- [config/config.py:11-254](file://config/config.py#L11-L254)
- [exceptions.py:10-64](file://exceptions.py#L10-L64)

章节来源
- [core/core.py:19-28](file://core/core.py#L19-L28)

## 性能考量
- 线程池优化：使用单个工作流线程串行处理样本工作流，避免为每个样本创建线程带来的上下文切换开销
- 定时器替代 sleep：使用 threading.Timer 替代 time.sleep，避免阻塞线程
- 锁粒度细化：将状态、样本、库存分别加锁，降低锁竞争
- 数据库访问：每个仓库方法内创建独立连接并在 finally 中关闭，保证线程安全与资源回收
- 结果生成：每分钟扫描一次 pending_results，批量生成结果，减少频繁唤醒

章节来源
- [core/workflow_mixin.py:15-43](file://core/workflow_mixin.py#L15-L43)
- [core/workflow_mixin.py:59-99](file://core/workflow_mixin.py#L59-L99)
- [core/core.py:205-221](file://core/core.py#L205-L221)
- [core/repository.py:31-38](file://core/repository.py#L31-L38)

## 故障排查指南
- 数据库初始化失败：检查 data 目录权限与 SQLite 可用性；异常类型为 DatabaseInitError
- 数据库操作异常：检查 on_board_samples 与 locked_carrier_info 表结构；异常类型为 DatabaseError
- 样本未找到：确认 sample_id 是否存在于 samples 字典；检查 receive_sample 与 manual_eject_sample 的调用
- 装载/卸载状态异常：检查自动化接口状态与远程控制状态；参考 LoadUnloadCommandStatus 枚举
- 工作流未触发：确认 sample_workflow_event 是否被设置；检查 _add_sample_to_workflow_queue 与 _process_sample_workflow_loop
- LIS 结果未发送：确认 LIS 客户端是否可用与回调是否注册；检查 register_result_callback 与 result_callback 调用

章节来源
- [exceptions.py:17-24](file://exceptions.py#L17-L24)
- [core/repository.py:75-83](file://core/repository.py#L75-L83)
- [core/workflow_mixin.py:15-43](file://core/workflow_mixin.py#L15-L43)
- [core/core.py:286-293](file://core/core.py#L286-L293)

## 结论
AtellicaCore 通过 mixin 模式实现了高度模块化的核心引擎，将状态、库存、队列、工作流与数据库访问解耦，既满足了复杂业务需求，又保持了良好的可维护性与扩展性。其线程安全设计与性能优化策略确保了在多并发场景下的稳定性与高效性。结合配置管理与异常体系，该核心引擎为 LAS/LIS 集成与 UI 交互提供了坚实基础。

## 附录

### 关键数据模型
```mermaid
classDiagram
class InstrumentHealth {
+automation_interface_status
+instrument_process_status
+lis_connection_status
+interface_positions
+remote_control_status
+lock_ownership
+processing_backlog
+sample_acquisition_delay
+on_board_tube_count
+completed_tube_count
}
class LockedCarrier {
+sample_id
+carrier_occupancy
}
class LoadUnloadResult {
+sample_id
+status
}
class CarrierInfo {
+carrier_occupancy
+sample_id
+sample_priority
+tube_height
+tube_diameter
}
```

图表来源
- [core/models.py:59-108](file://core/models.py#L59-L108)

### 核心状态与命令状态枚举
- 自动化接口状态：GREEN/RED/CRITICAL
- 仪器处理状态：GREEN/YELLOW/RED
- LIS 连接状态：CONNECTED/DISCONNECTED
- 远程控制状态：ONLINE/EXCHANGE/LOADING_ONLY/UNLOADING_ONLY
- 锁所有权：LOCKED_BY_INSTRUMENT/NOT_LOCKED
- 装载/卸载命令状态：SUCCESS/ERROR_LOCK_CARRIER/ERROR_AUTOMATION_INTERFACE/QUEUE_MISMATCH/INTERFACE_OFFLINE/SKIPPED/INSTRUMENT_SKIPPED/ERROR
- 样本处理状态：NO_TUBE_UNLOADED/PROCESSED_SUCCESSFULLY
- Carrier 占用状态：EMPTY/OCCUPIED/WITH_TUBE
- 库存状态：GREEN/YELLOW/RED

章节来源
- [core/constants.py:12-76](file://core/constants.py#L12-L76)