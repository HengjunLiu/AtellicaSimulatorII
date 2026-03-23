# API 参考文档

<cite>
**本文档引用的文件**
- [README.md](file://README.md)
- [main.py](file://main.py)
- [core/core.py](file://core/core.py)
- [core/models.py](file://core/models.py)
- [core/repository.py](file://core/repository.py)
- [las/las.py](file://las/las.py)
- [las/connection_mixin.py](file://las/connection_mixin.py)
- [las/protocol_mixin.py](file://las/protocol_mixin.py)
- [lis/lis.py](file://lis/lis.py)
- [lis/connection_mixin.py](file://lis/connection_mixin.py)
- [lis/protocol_mixin.py](file://lis/protocol_mixin.py)
- [ui/ui.py](file://ui/ui.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考虑](#性能考虑)
8. [故障排查指南](#故障排查指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介
本项目是一个精确模拟西门子医疗检验设备 Atellica Solution 的核心功能模拟器，支持与实验室自动化系统（LAS）和医院实验室信息系统（LIS）进行数据交互，并提供图形用户界面（GUI）与无 UI 的后台运行模式。系统采用模块化设计，核心模块包括：
- 核心模拟逻辑（core）
- LAS 通信模块（las）
- LIS 通信模块（lis）
- 用户界面模块（ui）
- 配置与日志模块（config/logger）

本参考文档面向二次开发与系统集成人员，提供完整的 API 接口说明、参数与返回值、异常处理、错误码、版本兼容性与迁移指南，并辅以架构图与流程图帮助理解。

## 项目结构
项目采用按功能域划分的模块化组织方式，核心模块通过接口交互，便于扩展与维护。

```mermaid
graph TB
subgraph "应用入口"
MAIN["main.py<br/>主程序入口"]
end
subgraph "核心模块"
CORE["core/core.py<br/>AtellicaCore"]
MODELS["core/models.py<br/>数据模型"]
REPO["core/repository.py<br/>SQLite仓库"]
end
subgraph "LAS 模块"
LAS_SERVER["las/las.py<br/>LASServer"]
LAS_CONN["las/connection_mixin.py<br/>连接管理"]
LAS_PROTO["las/protocol_mixin.py<br/>uRAP协议"]
end
subgraph "LIS 模块"
LIS_CLIENT["lis/lis.py<br/>LISClient"]
LIS_CONN["lis/connection_mixin.py<br/>连接管理"]
LIS_PROTO["lis/protocol_mixin.py<br/>ASTM协议"]
end
subgraph "UI 模块"
UI_APP["ui/ui.py<br/>AtellicaUI"]
end
MAIN --> CORE
MAIN --> LAS_SERVER
MAIN --> LIS_CLIENT
MAIN --> UI_APP
CORE --> REPO
LAS_SERVER --> LAS_CONN
LAS_SERVER --> LAS_PROTO
LIS_CLIENT --> LIS_CONN
LIS_CLIENT --> LIS_PROTO
UI_APP --> CORE
UI_APP --> LAS_SERVER
UI_APP --> LIS_CLIENT
```

**图表来源**
- [main.py:19-98](file://main.py#L19-L98)
- [core/core.py:31-111](file://core/core.py#L31-L111)
- [las/las.py:18-168](file://las/las.py#L18-L168)
- [lis/lis.py:15-79](file://lis/lis.py#L15-L79)
- [ui/ui.py:16-77](file://ui/ui.py#L16-L77)

**章节来源**
- [README.md:59-87](file://README.md#L59-L87)
- [main.py:19-98](file://main.py#L19-L98)

## 核心组件
本节概述系统的关键组件及其职责与对外暴露的公共接口。

- AtellicaCore（核心模拟逻辑）
  - 职责：设备状态管理、样本生命周期、队列管理、库存管理、数据库持久化、工作流调度
  - 关键接口：接收样本、生成结果、装载/卸载处理、状态查询、库存查询、队列操作等
  - 依赖：StatusMixin、InventoryMixin、QueueMixin、WorkflowMixin；SQLite 仓库

- LASServer（LAS 通信服务端）
  - 职责：uRAP 协议服务端，处理握手、初始化、Keep-Alive、队列与装载/卸载请求
  - 关键接口：start、stop、消息处理、ACK/NACK、协议构建与解析
  - 依赖：URAPProtocolMixin、ConnectionMixin、MessageHandlerMixin

- LISClient（LIS 通信客户端）
  - 职责：ASTM 协议客户端，连接 LIS、发送查询、接收工单、发送结果
  - 关键接口：get_apply（查询）、send_result（发送）、set_error_callback（错误回调）
  - 依赖：ASTMProtocolMixin、ConnectionMixin

- AtellicaUI（图形用户界面）
  - 职责：显示设备状态、库存编辑、在机标本管理、LIS 模拟、日志显示
  - 关键接口：状态更新、库存编辑弹窗、手动样本处理、日志刷新

**章节来源**
- [core/core.py:31-111](file://core/core.py#L31-L111)
- [las/las.py:18-168](file://las/las.py#L18-L168)
- [lis/lis.py:15-79](file://lis/lis.py#L15-L79)
- [ui/ui.py:16-77](file://ui/ui.py#L16-L77)

## 架构总览
系统采用“核心 + 通信 + UI”的分层架构，核心模块提供业务能力，通信模块负责与外部系统交互，UI 模块提供可视化与操作入口。

```mermaid
sequenceDiagram
participant User as "用户"
participant UI as "AtellicaUI"
participant Core as "AtellicaCore"
participant LAS as "LASServer"
participant LIS as "LISClient"
User->>UI : 启动模拟器
UI->>Core : 初始化核心状态
UI->>LAS : 启动LAS服务
UI->>LIS : 启动LIS客户端
UI->>UI : 定时刷新状态与日志
LAS-->>Core : 装载/卸载请求
Core-->>LAS : 返回处理结果
LIS-->>Core : 查询工单/发送结果
Core-->>LIS : 生成并发送结果
```

**图表来源**
- [main.py:58-85](file://main.py#L58-L85)
- [ui/ui.py:65-76](file://ui/ui.py#L65-L76)
- [core/core.py:294-374](file://core/core.py#L294-L374)
- [las/las.py:456-496](file://las/las.py#L456-L496)
- [lis/lis.py:144-319](file://lis/lis.py#L144-L319)

## 详细组件分析

### 核心 API（AtellicaCore）
AtellicaCore 提供设备状态管理、样本生命周期、队列与库存管理等核心能力。

- 接口概览
  - 接收样本：接收来自 LIS 的样本与测试工单，调度结果生成
  - 装载/卸载：处理 LAS 的装载/卸载请求，更新样本状态与计数
  - 状态查询：获取仪器健康状态、队列信息、锁定状态
  - 库存管理：测试项目与耗材库存的增删改查
  - 数据持久化：通过仓库层对 SQLite 数据库进行 CRUD

- 关键方法与签名（路径引用）
  - 接收样本：[core/core.py:294-374](file://core/core.py#L294-L374)
  - 生成结果：[core/core.py:205-285](file://core/core.py#L205-L285)
  - 装载/卸载：[core/core.py:503-667](file://core/core.py#L503-L667)
  - 状态查询：[core/core.py:375-424](file://core/core.py#L375-L424)
  - 库存查询：[core/core.py:425-458](file://core/core.py#L425-L458)

- 参数与返回值
  - receive_sample(sample_id, tests, patient_info) -> bool
  - process_load_unload(interface_position_index, carrier_occupancy, sample_id, tube_height, tube_diameter, elapsed_time) -> tuple
  - get_instrument_health() -> dict
  - get_test_inventory() -> dict
  - get_consumable_inventory() -> dict

- 异常与错误处理
  - 样本已存在：更新测试项目并调度结果生成
  - 无有效测试：返回 False 并记录告警
  - 装载/卸载状态：根据远程控制状态与锁定状态返回相应状态码

- 性能特征
  - 单线程工作流队列：避免频繁创建线程，降低上下文切换开销
  - 定时器管理：使用事件与定时器避免阻塞睡眠
  - 数据库：按需连接，保证线程安全

**章节来源**
- [core/core.py:31-111](file://core/core.py#L31-L111)
- [core/core.py:294-374](file://core/core.py#L294-L374)
- [core/core.py:503-667](file://core/core.py#L503-L667)
- [core/repository.py:17-265](file://core/repository.py#L17-L265)

### LAS API（LASServer）
LAS 服务端实现 uRAP 协议，负责与 LAS 客户端通信。

- 接口概览
  - 服务器生命周期：start、stop
  - 消息处理：握手、初始化、Keep-Alive、队列与装载/卸载
  - 协议支持：Handshake、Instrument Health、Test Inventory、Onboard Sample Info、Consumable Inventory、Transfer Status、Add/Skip/Clear Queue、Load/Unload

- 关键方法与签名（路径引用）
  - 服务器启动：[las/las.py:96-132](file://las/las.py#L96-L132)
  - 握手处理：[las/las.py:535-589](file://las/las.py#L535-L589)
  - 初始化完成：[las/las.py:499-534](file://las/las.py#L499-L534)
  - 连接处理：[las/connection_mixin.py:199-306](file://las/connection_mixin.py#L199-L306)
  - 协议构建与解析：[las/protocol_mixin.py:17-212](file://las/protocol_mixin.py#L17-L212)

- 参数与返回值
  - start()/stop()：void
  - _handle_handshake(conn, header, body)：void
  - _send_handshake_response(conn, return_sequence_id)：void
  - _process_connected_state(...)：void

- 异常与错误处理
  - 握手超时：断连并重置通信状态
  - 初始化超时：重置序列号并重启监听
  - Keep-Alive 失败：判定链路永久失效并断连重启

- 错误码（状态码映射）
  - 0x00：ACK
  - 0x01：NACK（消息未理解）
  - 0x03：消息类型不支持
  - 0x04：装载/卸载成功
  - 0x05：装载/卸载跳过
  - 0x06：装载/卸载错误（锁车）
  - 0x07：装载/卸载错误（接口离线）
  - 0x08：装载/卸载错误（队列不匹配/样本ID无效）

- 性能特征
  - Keep-Alive 线程统一管理，避免重复发送
  - 超时检查线程：定期扫描待处理消息与连接状态
  - 消息跟踪：基于序列号的超时与重试机制

```mermaid
sequenceDiagram
participant LASClient as "LAS客户端"
participant LASServer as "LASServer"
participant Core as "AtellicaCore"
LASClient->>LASServer : Handshake
LASServer-->>LASClient : Handshake Response
LASServer->>LASServer : 切换到初始化状态
LASClient->>LASServer : 初始化请求(健康/库存/队列)
LASServer-->>LASClient : ACK + 响应
LASServer->>LASServer : 初始化完成
LASServer-->>LASClient : Initialization Complete
LASClient->>LASServer : Connected消息(Keep-Alive/队列/装载/卸载)
LASServer->>Core : 处理装载/卸载请求
Core-->>LASServer : 返回处理结果
LASServer-->>LASClient : 响应(ACK/装载/卸载结果)
```

**图表来源**
- [las/las.py:499-534](file://las/las.py#L499-L534)
- [las/las.py:535-589](file://las/las.py#L535-L589)
- [las/connection_mixin.py:199-306](file://las/connection_mixin.py#L199-L306)
- [core/core.py:503-667](file://core/core.py#L503-L667)

**章节来源**
- [las/las.py:18-168](file://las/las.py#L18-L168)
- [las/connection_mixin.py:96-132](file://las/connection_mixin.py#L96-L132)
- [las/protocol_mixin.py:17-212](file://las/protocol_mixin.py#L17-L212)

### LIS API（LISClient）
LIS 客户端实现 ASTM 协议，负责与 LIS 服务器通信。

- 接口概览
  - 生命周期：start、stop
  - 查询工单：get_apply(barcode) -> list
  - 发送结果：send_result(barcode, test_items) -> (success, message)
  - 错误回调：set_error_callback(callback)

- 关键方法与签名（路径引用）
  - 查询工单：[lis/lis.py:144-212](file://lis/lis.py#L144-L212)
  - 发送结果：[lis/lis.py:221-319](file://lis/lis.py#L221-L319)
  - 连接管理：[lis/connection_mixin.py:15-73](file://lis/connection_mixin.py#L15-L73)
  - 协议解析与构建：[lis/protocol_mixin.py:43-207](file://lis/protocol_mixin.py#L43-L207)

- 参数与返回值
  - get_apply(barcode) -> list：返回测试项目列表（带名称）
  - send_result(barcode, test_items) -> (bool, str)：成功/失败与消息
  - set_error_callback(callback)：void

- 异常与错误处理
  - 未连接：返回空列表或缓存结果
  - 状态不为 idle：缓存结果并返回提示
  - 条码不一致：触发错误回调并恢复空闲状态
  - 连接断开：自动重连并恢复状态

- 错误码与状态
  - 状态：idle/sending/receiving
  - 条码不一致：触发错误回调，记录日志

- 性能特征
  - 连接循环：自动重连与状态检查
  - 缓存机制：响应缓存与待发送结果缓存
  - 发送限速：发送结果后短暂延迟避免过快

```mermaid
sequenceDiagram
participant LISClient as "LISClient"
participant LIS as "LIS服务器"
participant Core as "AtellicaCore"
LISClient->>LIS : ENQ + 查询消息
LIS-->>LISClient : 订单/患者记录 + EOT
LISClient->>LISClient : 解析并校验条码
LISClient->>Core : 接收样本(条码, 测试, 患者信息)
Core-->>LISClient : 接收成功
LISClient-->>LIS : ACK
LISClient->>Core : 生成结果
Core-->>LISClient : 触发结果回调
LISClient->>LIS : ENQ + 结果消息 + EOT
LIS-->>LISClient : ACK
```

**图表来源**
- [lis/lis.py:144-319](file://lis/lis.py#L144-L319)
- [lis/connection_mixin.py:224-302](file://lis/connection_mixin.py#L224-L302)
- [lis/protocol_mixin.py:43-207](file://lis/protocol_mixin.py#L43-L207)
- [core/core.py:205-285](file://core/core.py#L205-L285)

**章节来源**
- [lis/lis.py:15-79](file://lis/lis.py#L15-L79)
- [lis/connection_mixin.py:15-73](file://lis/connection_mixin.py#L15-L73)
- [lis/protocol_mixin.py:43-207](file://lis/protocol_mixin.py#L43-L207)

### UI API（AtellicaUI）
图形用户界面提供设备状态显示、参数配置、库存编辑、在机标本管理与日志查看。

- 接口概览
  - 初始化：创建窗口、组件、日志回调
  - 状态更新：定时刷新设备状态与队列信息
  - 参数配置：更新自动化接口、仪器处理、LIS 连接状态
  - 库存编辑：测试项目与耗材库存的增删改查
  - 手动样本处理：显示提示、输入样本ID、完成操作
  - 日志显示：LAS 与 LIS 日志滚动显示

- 关键方法与签名（路径引用）
  - 初始化与启动：[ui/ui.py:19-77](file://ui/ui.py#L19-L77)
  - 状态更新循环：[ui/ui.py:300-311](file://ui/ui.py#L300-L311)
  - 参数更新：[ui/ui.py:555-598](file://ui/ui.py#L555-L598)
  - 库存编辑弹窗：[ui/ui.py:600-759](file://ui/ui.py#L600-L759)
  - 日志更新：[ui/ui.py:537-554](file://ui/ui.py#L537-L554)

- 参数与返回值
  - 初始化：AtellicaUI(config_manager, logger, core, las_server, lis_client)
  - _update_status()：void
  - _show_inventory_editor()：void
  - _on_las_log_received/log_lis_received：void

- 异常与错误处理
  - UI 线程异常：捕获并记录错误，不影响主循环
  - 日志缓冲区：限制最大行数，避免内存膨胀

- 性能特征
  - 状态与日志更新线程：分别以 2s 与 1s 间隔刷新
  - 日志缓冲区：最多 500 行，超出截断保留最新内容

**章节来源**
- [ui/ui.py:16-77](file://ui/ui.py#L16-L77)
- [ui/ui.py:300-311](file://ui/ui.py#L300-L311)
- [ui/ui.py:537-554](file://ui/ui.py#L537-L554)

## 依赖关系分析

```mermaid
graph TB
MAIN["main.py"] --> CORE["core/core.py"]
MAIN --> LAS["las/las.py"]
MAIN --> LIS["lis/lis.py"]
MAIN --> UI["ui/ui.py"]
CORE --> REPO["core/repository.py"]
LAS --> LAS_CONN["las/connection_mixin.py"]
LAS --> LAS_PROTO["las/protocol_mixin.py"]
LIS --> LIS_CONN["lis/connection_mixin.py"]
LIS --> LIS_PROTO["lis/protocol_mixin.py"]
UI --> CORE
UI --> LAS
UI --> LIS
```

**图表来源**
- [main.py:11-16](file://main.py#L11-L16)
- [core/core.py:19-28](file://core/core.py#L19-L28)
- [las/las.py:13-16](file://las/las.py#L13-L16)
- [lis/lis.py:11-12](file://lis/lis.py#L11-L12)

**章节来源**
- [main.py:11-16](file://main.py#L11-L16)
- [core/core.py:19-28](file://core/core.py#L19-L28)

## 性能考虑
- 线程模型
  - 核心：单线程工作流队列 + 定时器，避免高并发场景下的线程竞争
  - LAS：Keep-Alive 独立线程，超时检查线程，连接接受线程
  - LIS：连接循环线程 + 接收线程 + 状态检查线程
- 内存与日志
  - UI 日志缓冲区限制为 500 行，避免长时间运行内存膨胀
  - 数据库按需连接，减少连接开销
- 网络与协议
  - LAS 采用 Keep-Alive 与超时重试机制，提升链路稳定性
  - LIS 使用 ENQ/ACK/EOT 控制字符，确保消息有序传输

## 故障排查指南
- LAS 握手失败
  - 现象：连接建立后未收到握手消息，超时断连
  - 处理：检查 LAS 客户端是否正确发送握手；查看系统日志定位超时细节
  - 参考：[las/connection_mixin.py:408-450](file://las/connection_mixin.py#L408-L450)

- LAS 初始化超时
  - 现象：握手后未在阈值时间内完成初始化请求
  - 处理：确认是否缺少必要的初始化请求（如 clear_queue、transfer_status 等）
  - 参考：[las/connection_mixin.py:451-499](file://las/connection_mixin.py#L451-L499)

- LIS 条码不一致
  - 现象：查询条码与订单样本ID不一致，触发错误回调
  - 处理：检查 LIS 服务器返回的样本ID；在 UI 中查看错误提示
  - 参考：[lis/protocol_mixin.py:140-159](file://lis/protocol_mixin.py#L140-L159)

- 结果重复发送
  - 现象：由于调度重复导致结果多次发送
  - 处理：检查调度去重逻辑，避免重复调度
  - 参考：[core/core.py:338-347](file://core/core.py#L338-L347)

- Keep-Alive 失败
  - 现象：Keep-Alive 超过最大重试次数，判定链路永久失效
  - 处理：检查网络连通性与超时配置；系统将自动断连并重启监听
  - 参考：[las/connection_mixin.py:332-367](file://las/connection_mixin.py#L332-L367)

**章节来源**
- [las/connection_mixin.py:408-499](file://las/connection_mixin.py#L408-L499)
- [lis/protocol_mixin.py:140-159](file://lis/protocol_mixin.py#L140-L159)
- [core/core.py:338-347](file://core/core.py#L338-L347)

## 结论
本参考文档系统梳理了 AtellicaSimulator 的核心模块与对外 API，涵盖 LAS 与 LIS 通信协议、核心业务逻辑、UI 交互与错误处理机制。通过模块化设计与完善的异常处理，系统具备良好的可扩展性与稳定性，适合在测试与集成环境中使用。二次开发者可依据本文档快速理解接口签名、参数约束与错误码，实现定制化扩展与系统集成。

## 附录

### 版本兼容性与废弃策略
- 版本号：v1.7.0（见 UI 模块版本常量）
- 兼容性：遵循语义化版本，主版本号变更时可能存在破坏性改动
- 迁移指南
  - 协议更新：关注 uRAP/ASTM 协议字段变化，确保消息构建与解析兼容
  - API 变更：如出现参数或返回值调整，需同步更新调用方
  - 配置迁移：新增配置项时，建议提供默认值并兼容旧配置文件

**章节来源**
- [ui/ui.py:14](file://ui/ui.py#L14)
- [README.md:335-411](file://README.md#L335-L411)