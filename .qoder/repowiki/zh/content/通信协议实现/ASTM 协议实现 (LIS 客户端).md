# ASTM 协议实现 (LIS 客户端)

<cite>
**本文档引用的文件**
- [README.md](file://README.md)
- [main.py](file://main.py)
- [config/config.py](file://config/config.py)
- [core/constants.py](file://core/constants.py)
- [core/models.py](file://core/models.py)
- [core/status_mixin.py](file://core/status_mixin.py)
- [core/inventory_mixin.py](file://core/inventory_mixin.py)
- [core/core.py](file://core/core.py)
- [las/constants.py](file://las/constants.py)
- [las/protocol_mixin.py](file://las/protocol_mixin.py)
- [las/las.py](file://las/las.py)
- [lis/constants.py](file://lis/constants.py)
- [lis/protocol_mixin.py](file://lis/protocol_mixin.py)
- [lis/lis.py](file://lis/lis.py)
- [exceptions.py](file://exceptions.py)
- [tests/test_urap_commands.py](file://tests/test_urap_commands.py)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考虑](#性能考虑)
8. [故障排除指南](#故障排除指南)
9. [结论](#结论)
10. [附录](#附录)

## 简介
本文件面向医院实验室信息系统（LIS）集成场景，系统性阐述 ASTM E1381/E1394 协议在 AtellicaSimulator 中的客户端实现。文档聚焦以下关键能力：
- 工单查询（Query）：向 LIS 查询样本申请项目
- 结果发送（Result）：将仪器生成的测试结果回传 LIS
- 患者信息处理（Patient）：解析并存储患者基本信息
- 测试项目查询：通过核心模块库存管理支撑测试能力
- 连接管理：基于 TCP/IP 的连接生命周期管理
- 消息解析与构建：ASTM 记录类型、分隔符、校验和算法
- 协议状态管理：客户端状态机与超时处理
- 重连机制：LIS 断线后的自动重连策略
- 错误处理与调试：异常类型、日志记录与排障方法

## 项目结构
系统采用模块化设计，LIS 客户端位于独立模块，通过核心模块 AtellicaCore 与仪器状态、库存、队列、工作流等能力解耦。

```mermaid
graph TB
subgraph "应用入口"
MAIN["main.py<br/>主程序入口"]
end
subgraph "配置与日志"
CFG["config/config.py<br/>配置管理"]
LOG["logger/Logger<br/>日志模块"]
end
subgraph "核心模块"
CORE["core/core.py<br/>AtellicaCore"]
MODELS["core/models.py<br/>数据模型"]
STATUS["core/status_mixin.py<br/>状态管理"]
INV["core/inventory_mixin.py<br/>库存管理"]
CONST["core/constants.py<br/>常量枚举"]
end
subgraph "LAS 服务端"
LAS_CONST["las/constants.py<br/>uRAP常量"]
LAS_PM["las/protocol_mixin.py<br/>uRAP协议混入"]
LAS_SRV["las/las.py<br/>LASServer"]
end
subgraph "LIS 客户端"
LIS_CONST["lis/constants.py<br/>ASTM常量"]
LIS_PM["lis/protocol_mixin.py<br/>ASTM协议混入"]
LIS_CLI["lis/lis.py<br/>LISClient"]
end
MAIN --> CFG
MAIN --> LOG
MAIN --> CORE
MAIN --> LAS_SRV
MAIN --> LIS_CLI
CORE --> MODELS
CORE --> STATUS
CORE --> INV
CORE --> CONST
LAS_SRV --> LAS_CONST
LAS_SRV --> LAS_PM
LIS_CLI --> LIS_CONST
LIS_CLI --> LIS_PM
```

图表来源
- [main.py:19-98](file://main.py#L19-L98)
- [config/config.py:11-254](file://config/config.py#L11-L254)
- [core/core.py:31-111](file://core/core.py#L31-L111)
- [las/las.py:18-167](file://las/las.py#L18-L167)
- [lis/lis.py:15-79](file://lis/lis.py#L15-L79)

章节来源
- [README.md:59-87](file://README.md#L59-L87)
- [main.py:19-98](file://main.py#L19-L98)

## 核心组件
- AtellicaCore：设备状态、样本生命周期、队列与工作流、库存管理、数据库持久化
- LISClient：ASTM 协议客户端，负责与 LIS 服务器建立连接、发送/接收消息、结果缓存与重发
- ASTMProtocolMixin：ASTM 协议解析与构建、校验和计算、ACK/NACK 处理
- ConnectionMixin（由 LISClient 实现）：TCP 连接管理、状态机、重连与超时
- 常量与模型：ASTM 控制字符、分隔符、记录类型；数据模型与状态枚举

章节来源
- [core/core.py:31-111](file://core/core.py#L31-L111)
- [lis/lis.py:15-79](file://lis/lis.py#L15-L79)
- [lis/protocol_mixin.py:10-11](file://lis/protocol_mixin.py#L10-L11)
- [lis/constants.py:8-39](file://lis/constants.py#L8-L39)
- [core/models.py:59-108](file://core/models.py#L59-L108)
- [core/constants.py:12-76](file://core/constants.py#L12-L76)

## 架构总览
LIS 客户端与核心模块协作，形成“协议适配层 + 业务逻辑层”的双层架构：
- 协议适配层：LISClient + ASTMProtocolMixin，负责网络收发、消息解析与构建、校验和、ACK/NACK
- 业务逻辑层：AtellicaCore，负责样本接收、测试项目解析、结果生成、状态更新与持久化

```mermaid
sequenceDiagram
participant LIS as "LIS服务器"
participant CLI as "LISClient"
participant MIX as "ASTMProtocolMixin"
participant CORE as "AtellicaCore"
Note over CLI : 连接建立与状态管理
CLI->>LIS : 建立TCP连接
CLI->>CLI : 连接状态=connected<br/>状态机=空闲(idle)
Note over CLI,MIX : 工单查询流程
CLI->>MIX : 构建查询消息(Query)
MIX-->>CLI : 返回查询消息
CLI->>LIS : 发送查询消息
LIS-->>CLI : 返回订单/患者记录
CLI->>MIX : 解析消息(_process_message)
MIX->>CORE : 接收样本(receive_sample)
CORE-->>MIX : 样本接收结果
MIX-->>CLI : 写入响应缓存(get_apply可用)
Note over CLI,MIX : 结果发送流程
CLI->>MIX : 构建结果消息(Result)
MIX-->>CLI : 返回结果消息
CLI->>LIS : 发送结果消息
LIS-->>CLI : 返回ACK/NACK
CLI->>CLI : 若NACK则缓存并重试
```

图表来源
- [lis/lis.py:144-212](file://lis/lis.py#L144-L212)
- [lis/protocol_mixin.py:43-207](file://lis/protocol_mixin.py#L43-L207)
- [core/core.py:294-374](file://core/core.py#L294-L374)

## 详细组件分析

### LISClient（ASTM 协议客户端）
- 角色定位：LIS 通信的客户端，负责与 LIS 服务器建立连接、发送/接收 ASTM 消息、管理状态机与缓存
- 关键职责：
  - get_apply：向 LIS 查询样本工单，支持缓存与超时控制
  - send_result：构建并发送结果消息，支持断线缓存与重发
  - _send_pending_results：LIS 重连后批量发送缓存结果
  - set_error_callback：错误回调，用于 UI 层提示条码不一致等错误
- 状态管理：idle/sending/receiving，配合 last_activity_time 实现超时检查
- 缓存机制：response_cache（查询响应缓存）、pending_results（结果缓存）

```mermaid
classDiagram
class LISClient {
-config_manager
-logger
-core
-client_socket
-is_running
-is_connected
-receive_thread
-buffer
-connection_lock
-state
-last_activity_time
-state_check_thread
-current_query_barcode
-error_callback
-response_cache
-response_cache_lock
-pending_results
-pending_results_lock
+get_apply(barcode) list
+send_result(barcode, test_items) (bool, str)
+set_error_callback(callback)
-_receive_sample(sample_id, tests, patient_info)
-_send_pending_results()
}
class ASTMProtocolMixin {
+_send_ack()
+_process_buffer_with_eot()
+_process_message(message)
+_parse_patient_record(fields) dict
+_parse_order_record(fields) dict
+_build_result_message(sample_info) str
+_build_query_message(barcode) str
+_get_test_name(test_code) str
}
LISClient --> ASTMProtocolMixin : "继承"
```

图表来源
- [lis/lis.py:15-368](file://lis/lis.py#L15-L368)
- [lis/protocol_mixin.py:10-590](file://lis/protocol_mixin.py#L10-L590)

章节来源
- [lis/lis.py:15-368](file://lis/lis.py#L15-L368)
- [lis/protocol_mixin.py:10-590](file://lis/protocol_mixin.py#L10-L590)

### ASTMProtocolMixin（ASTM 协议解析与构建）
- 消息解析：
  - 忽略功能字符（EOT/ENQ/ACK/CR/LF），剥离 ETX 后的校验和
  - 按记录分隔符拆分记录，识别记录类型（Header/Patient/Order/Result/Terminator/Query）
  - 解析患者记录（Patient）与订单记录（Order），提取样本ID与测试项目
  - 条码一致性校验：若与当前查询条码不一致，触发错误回调并清空状态
- 消息构建：
  - 查询消息（Query）：包含样本ID、测试请求、订单标志等字段
  - 结果消息（Result）：包含头记录、患者记录、订单记录、制造商信息、结果记录、注释记录、终止记录
  - 校验和：二进制和算法，取模 256，十六进制两位表示
- ACK/NACK：通过发送 ASCII 控制字符实现

```mermaid
flowchart TD
Start(["进入消息处理"]) --> FilterFunc["过滤功能字符<br/>EOT/ENQ/ACK/CR/LF"]
FilterFunc --> StripETX["剥离ETX后的校验和"]
StripETX --> SplitRec["按记录分隔符拆分记录"]
SplitRec --> LoopRec{"遍历记录"}
LoopRec --> |Header| ParseHeader["解析头记录"]
LoopRec --> |Patient| ParsePatient["解析患者记录"]
LoopRec --> |Order| ParseOrder["解析订单记录<br/>提取样本ID与测试项目"]
LoopRec --> |Result| ParseResult["解析结果记录"]
LoopRec --> |Terminator| ParseTerminator["解析终止记录"]
LoopRec --> |Query| IsQuery["标记为查询响应"]
LoopRec --> |其他| NextRec["跳过无效记录"]
ParseOrder --> CheckBarcode{"条码匹配？"}
CheckBarcode --> |否| ErrCallback["错误回调<br/>清空状态"]
CheckBarcode --> |是| StoreCache["写入响应缓存"]
StoreCache --> ReceiveSample["调用核心接收样本"]
ReceiveSample --> End(["结束"])
ParseTerminator --> ReceiveSample
ParseTerminator --> End
ErrCallback --> End
NextRec --> LoopRec
```

图表来源
- [lis/protocol_mixin.py:43-207](file://lis/protocol_mixin.py#L43-L207)

章节来源
- [lis/protocol_mixin.py:43-207](file://lis/protocol_mixin.py#L43-L207)

### ASTM 协议常量与分隔符
- 控制字符：ENQ、ACK、NAK、EOT、STX、ETX、ETB、CR、LF
- 分隔符：记录分隔符（CR）、字段分隔符（|）、组件分隔符（^）、重复分隔符（~）、转义分隔符（\）
- 记录类型：Header（H）、Patient（P）、Order（O）、Result（R）、Comment（C）、Terminator（L）、Query（Q）

章节来源
- [lis/constants.py:8-39](file://lis/constants.py#L8-L39)

### 连接管理与状态机
- 连接管理：
  - TCP 连接建立与断开
  - 连接状态：connected/disconnected
  - 重连间隔配置（可配置）
- 状态机：
  - idle：空闲
  - sending：发送中
  - receiving：接收中
  - last_activity_time：用于超时判断
- 超时与重试：
  - 查询超时：get_apply 等待响应最长 5 秒
  - NACK 重试：达到最大重试次数后触发连接重置
- 缓存与重发：
  - pending_results：断线期间缓存结果，重连后批量发送

章节来源
- [lis/lis.py:35-61](file://lis/lis.py#L35-L61)
- [lis/lis.py:108-141](file://lis/lis.py#L108-L141)
- [lis/protocol_mixin.py:13-24](file://lis/protocol_mixin.py#L13-L24)

### 核心模块（AtellicaCore）与 LIS 集成
- receive_sample：接收来自 LIS 的样本与测试项目，更新库存有效性，调度结果生成
- register_result_callback：注册结果生成回调，供核心模块在结果生成完成后通知 LIS
- get_apply：通过 LISClient 的 get_apply 获取申请项目，支持缓存与超时
- send_result：通过 LISClient 的 send_result 发送结果，支持断线缓存与重发

```mermaid
sequenceDiagram
participant CORE as "AtellicaCore"
participant LIS as "LISClient"
participant MIX as "ASTMProtocolMixin"
participant DB as "数据库"
CORE->>LIS : get_apply(barcode)
LIS->>MIX : 构建查询消息
MIX-->>LIS : 返回查询消息
LIS->>LIS : 等待响应(最多5秒)
LIS-->>MIX : 解析响应(含条码校验)
MIX-->>LIS : 写入响应缓存
LIS-->>CORE : 返回申请项目列表
CORE->>LIS : send_result(barcode, test_items)
LIS->>MIX : 构建结果消息
MIX-->>LIS : 返回结果消息
LIS->>LIS : 若未连接则缓存
LIS->>LIS : 若状态非idle则缓存
LIS->>LIS : 发送消息并处理ACK/NACK
LIS-->>CORE : 返回发送结果
CORE->>DB : 持久化样本状态
```

图表来源
- [core/core.py:294-374](file://core/core.py#L294-L374)
- [lis/lis.py:144-319](file://lis/lis.py#L144-L319)
- [lis/protocol_mixin.py:309-478](file://lis/protocol_mixin.py#L309-L478)

章节来源
- [core/core.py:294-374](file://core/core.py#L294-L374)
- [lis/lis.py:144-319](file://lis/lis.py#L144-L319)

### 错误处理与异常体系
- 异常类型：
  - ProtocolError：协议相关错误基类
  - MessageParseError：消息解析失败
  - ChecksumError：校验和验证失败
  - HandshakeError：握手流程错误
  - CommunicationError：通信错误基类
  - ConnectionTimeoutError：连接超时
  - KeepAliveTimeoutError：Keep-Alive 超时
- 错误传播与日志：
  - LISClient 在解析消息、发送结果、连接管理等环节记录错误日志
  - set_error_callback 用于 UI 层提示条码不一致等错误

章节来源
- [exceptions.py:10-64](file://exceptions.py#L10-L64)
- [lis/protocol_mixin.py:13-24](file://lis/protocol_mixin.py#L13-L24)
- [lis/lis.py:144-212](file://lis/lis.py#L144-L212)

## 依赖关系分析

```mermaid
graph LR
MAIN["main.py"] --> CFG["config/config.py"]
MAIN --> LOG["logger/Logger"]
MAIN --> CORE["core/core.py"]
MAIN --> LAS["las/las.py"]
MAIN --> LIS["lis/lis.py"]
CORE --> MODELS["core/models.py"]
CORE --> STATUS["core/status_mixin.py"]
CORE --> INV["core/inventory_mixin.py"]
CORE --> CONST["core/constants.py"]
LAS --> LAS_CONST["las/constants.py"]
LAS --> LAS_PM["las/protocol_mixin.py"]
LIS --> LIS_CONST["lis/constants.py"]
LIS --> LIS_PM["lis/protocol_mixin.py"]
```

图表来源
- [main.py:19-98](file://main.py#L19-L98)
- [core/core.py:31-111](file://core/core.py#L31-L111)
- [las/las.py:18-167](file://las/las.py#L18-L167)
- [lis/lis.py:15-79](file://lis/lis.py#L15-L79)

章节来源
- [main.py:19-98](file://main.py#L19-L98)

## 性能考虑
- 连接与状态管理：
  - 使用线程锁保护共享状态（连接、缓存、队列），避免竞态
  - 状态机与 last_activity_time 降低轮询频率，减少 CPU 占用
- 缓存与批处理：
  - pending_results 批量发送，避免频繁网络抖动
  - response_cache 减少重复查询
- 解析与构建：
  - 过滤功能字符与剥离校验和提升解析效率
  - 校验和计算采用二进制和算法，复杂度 O(n)，n 为消息长度
- 线程模型：
  - 核心模块使用单线程工作流队列，避免大量线程创建与上下文切换

[本节为通用性能讨论，无需列出具体文件来源]

## 故障排除指南
- LIS 无法连接/断线重连
  - 检查 LIS 服务器地址与端口配置
  - 查看连接状态与重连间隔配置
  - 确认网络防火墙允许 TCP 通信
- 条码不一致错误
  - 当收到的样本ID与当前查询条码不一致时，LISClient 会触发错误回调
  - 检查 LIS 返回的订单记录是否匹配查询条码
- 结果发送失败
  - 若状态非 idle 或未连接，LISClient 会缓存结果
  - 重连后调用 _send_pending_results 批量发送
- 超时问题
  - get_apply 查询超时约 5 秒
  - ACK/NACK 超时与最大重试次数可在配置中调整
- 日志定位
  - LIS 通信日志：logs/lis_communication.log
  - 系统运行日志：atellica_simulator.log
  - 使用错误回调与日志记录快速定位问题

章节来源
- [config/config.py:69-74](file://config/config.py#L69-L74)
- [lis/lis.py:108-141](file://lis/lis.py#L108-L141)
- [lis/protocol_mixin.py:13-24](file://lis/protocol_mixin.py#L13-L24)
- [exceptions.py:56-63](file://exceptions.py#L56-L63)

## 结论
本实现严格遵循 ASTM E1381/E1394 协议规范，结合 AtellicaCore 的样本生命周期管理，提供了完整的 LIS 客户端能力：
- 工单查询与患者信息解析
- 结果消息构建与发送
- 断线缓存与重连重发
- 状态机与超时控制
- 错误处理与日志记录

该架构具备良好的扩展性与可维护性，适合在医院实验室信息系统集成环境中部署与运维。

[本节为总结性内容，无需列出具体文件来源]

## 附录

### ASTM 协议交互示例（文字描述）
- 工单查询（Query）
  - 客户端构建 Query 消息，包含样本ID与测试请求
  - LIS 返回订单记录与患者记录，客户端解析并校验条码一致性
  - 解析结果写入响应缓存，供 get_apply 使用
- 结果发送（Result）
  - 客户端构建包含头、患者、订单、制造商、结果、注释、终止记录的完整消息
  - 计算校验和并发送，处理 ACK/NACK，必要时缓存并重发

章节来源
- [lis/protocol_mixin.py:480-573](file://lis/protocol_mixin.py#L480-L573)
- [lis/protocol_mixin.py:309-478](file://lis/protocol_mixin.py#L309-L478)

### 配置要点
- LIS 服务器地址与端口
- 结果延迟（生成结果到可发送的时间间隔）
- 最大连接数与重连间隔
- 日志级别与输出目标

章节来源
- [config/config.py:69-74](file://config/config.py#L69-L74)
- [config/config.py:30-130](file://config/config.py#L30-L130)

### 测试参考
- uRAP 指令实现测试：验证队列管理、装载/卸载、传输状态等功能
- 测试文件路径：tests/test_urap_commands.py

章节来源
- [tests/test_urap_commands.py:19-237](file://tests/test_urap_commands.py#L19-L237)