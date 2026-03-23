# LAS 通信 API

<cite>
**本文档引用的文件**
- [las.py](file://las/las.py)
- [constants.py](file://las/constants.py)
- [connection_mixin.py](file://las/connection_mixin.py)
- [protocol_mixin.py](file://las/protocol_mixin.py)
- [handler_mixin.py](file://las/handler_mixin.py)
- [exceptions.py](file://exceptions.py)
- [models.py](file://core/models.py)
- [Atellica_Solution_LAS_Interface_Guide.md](file://Atellica_Solution_LAS_Interface_Guide.md)
- [README.md](file://README.md)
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
本文件为 LAS 通信 API 的完整技术文档，面向实验室自动化系统（LAS）与 Atellica Solution 模拟器之间的 uRAP 协议通信。文档覆盖 LASServer 类的公共接口、uRAP 协议实现、连接管理、消息处理、状态机控制、握手协议、健康状态查询、库存查询、装载/卸载处理、队列管理等核心功能，并提供协议常量定义、消息格式说明、错误码列表、调用流程示例、参数验证规则、异常处理机制、生命周期管理、并发处理能力与性能优化策略，帮助集成方准确对接 LAS 系统。

## 项目结构
LAS 通信模块采用混入类（Mixin）设计，将协议解析、连接管理、消息处理等功能拆分为独立模块，LASServer 作为聚合类组合这些混入，形成完整的 uRAP 服务端实现。

```mermaid
graph TB
subgraph "LAS 通信模块"
LASServer["LASServer<br/>聚合类"]
URAP["URAPProtocolMixin<br/>协议解析/构建"]
Conn["ConnectionMixin<br/>连接/心跳/超时"]
Handler["MessageHandlerMixin<br/>消息处理/响应发送"]
end
subgraph "核心模块"
Core["AtellicaCore<br/>设备状态/样本处理"]
end
subgraph "外部系统"
LASClient["LAS 客户端<br/>uRAP 客户端"]
end
LASServer --> URAP
LASServer --> Conn
LASServer --> Handler
LASServer --> Core
LASClient --> LASServer
```

图表来源
- [las.py:18-167](file://las/las.py#L18-L167)
- [protocol_mixin.py:14-148](file://las/protocol_mixin.py#L14-L148)
- [connection_mixin.py:14-132](file://las/connection_mixin.py#L14-L132)
- [handler_mixin.py:14-15](file://las/handler_mixin.py#L14-L15)

章节来源
- [las.py:18-167](file://las/las.py#L18-L167)
- [README.md:67-87](file://README.md#L67-L87)

## 核心组件
- LASServer：uRAP 服务端核心类，负责握手、初始化、连接状态管理、消息分发与处理、ACK/NACK、Keep-Alive、超时与重试、主动推送等。
- URAPProtocolMixin：uRAP 协议解析与消息构建，包含消息头/体/尾格式、校验和计算、ACK/NACK 发送。
- ConnectionMixin：TCP 连接生命周期管理、Keep-Alive 循环、超时检查线程、握手/初始化超时、连接断连重置。
- MessageHandlerMixin：各类 uRAP 请求的处理与响应发送，包括健康状态、库存、传输状态、装载/卸载、队列管理等。

章节来源
- [las.py:18-167](file://las/las.py#L18-L167)
- [protocol_mixin.py:14-148](file://las/protocol_mixin.py#L14-L148)
- [connection_mixin.py:14-132](file://las/connection_mixin.py#L14-L132)
- [handler_mixin.py:14-15](file://las/handler_mixin.py#L14-L15)

## 架构总览
LASServer 采用“监听-握手-初始化-连接”的四段式会话状态机，配合 Keep-Alive 心跳与超时重试机制，确保与 LAS 的稳定通信。

```mermaid
stateDiagram-v2
[*] --> 监听模式
监听模式 --> 握手接收 : 收到 Handshake
握手接收 --> 初始化模式 : 收到握手 ACK
初始化模式 --> 连接模式 : 发送 Initialization Complete + 收到 ACK
连接模式 --> 连接模式 : Keep-Alive/业务消息
连接模式 --> 监听模式 : 连接断开/超时重置
```

图表来源
- [las.py:362-495](file://las/las.py#L362-L495)
- [connection_mixin.py:307-499](file://las/connection_mixin.py#L307-L499)

## 详细组件分析

### LASServer 类接口与状态机
- 初始化与配置
  - 读取配置并设置主机、端口、超时、重试、Keep-Alive 参数。
  - 初始化会话状态、消息跟踪、序列号、连接集合与锁。
- 生命周期管理
  - start()/stop()：启动/停止服务器，创建监听 socket，启动连接接受线程与超时检查线程。
  - _accept_connections()：接受新连接，记录连接状态，为每个连接启动处理线程。
  - _handle_connection()：接收数据、缓冲区解析、消息分发、异常处理与连接清理。
- 会话状态机
  - 监听模式（listening）：仅接受 Handshake；非法消息发送 NACK。
  - 初始化模式（initialization）：接受 Clear Queue、Instrument Health、Test Inventory、Onboard Sample Info、Transfer Status、Consumable Inventory 请求；完成后发送 Initialization Complete。
  - 连接模式（connected）：接受 Keep-Alive、Add/Skip/Clear Queue、Load/Unload 请求。
- 消息处理
  - _process_message()：解析消息、记录原始数据、分发至状态机处理。
  - _handle_ack()：处理 ACK/NACK，移除待处理消息、NACK 重试计数、握手/初始化状态切换。
- 连接重置
  - _disconnect_reset_and_restart()：断连-重置-重启完整流程，等待等待期后重启监听。
  - _handle_connection_reset()：重置消息跟踪、会话状态、序列号等。

章节来源
- [las.py:21-167](file://las/las.py#L21-L167)
- [las.py:171-242](file://las/las.py#L171-L242)
- [las.py:245-293](file://las/las.py#L245-L293)
- [las.py:294-358](file://las/las.py#L294-L358)
- [las.py:362-495](file://las/las.py#L362-L495)

### uRAP 协议实现（URAPProtocolMixin）
- 消息格式
  - 头部：STX(1) + 消息长度(2) + 序列号(2) + 返回序列号(2) + 消息类型(2) + 时间戳(8) + 仪器ID(1)
  - 尾部：校验和(2) + ETX(1)
- 解析与构建
  - _parse_message()：校验长度与校验和，返回头部、消息体、尾部。
  - _build_message()：生成消息头、计算校验和、封装完整消息，支持跟踪消息用于超时检查。
  - _send_ack()：发送 ACK/NACK，返回码 0x00=ACK、0x01=NACK、0x03=Message Type Not Supported。
- 时间戳
  - _get_current_timestamp()：本地时间，格式为年(2)月(1)日(1)时(1)分(1)秒(1)毫秒(2)，基准年为 2000。

章节来源
- [protocol_mixin.py:17-79](file://las/protocol_mixin.py#L17-L79)
- [protocol_mixin.py:93-148](file://las/protocol_mixin.py#L93-L148)
- [protocol_mixin.py:173-212](file://las/protocol_mixin.py#L173-L212)

### 连接管理与超时（ConnectionMixin）
- Keep-Alive
  - _keep_alive_loop()：周期性发送 Keep-Alive，避免无活动超时。
  - _send_keepalive()/_handle_keepalive()：发送与处理 Keep-Alive。
- 超时检查
  - _run_timeout_check()：检查待处理消息超时（含 Keep-Alive 特殊处理）、握手超时、初始化序列超时。
  - 握手超时：连接建立后超过握手超时未收到 Handshake，主动断连并重置。
  - 初始化超时：进入初始化状态后超过超时未完成初始化，重置并重启监听。
- 连接生命周期
  - start()/stop()：启动/停止服务器。
  - _accept_connections()/_handle_connection()：接受连接、处理消息、异常与清理。
  - _disconnect_reset_and_restart()：断连-重置-重启完整流程。

章节来源
- [connection_mixin.py:17-85](file://las/connection_mixin.py#L17-L85)
- [connection_mixin.py:163-306](file://las/connection_mixin.py#L163-L306)
- [connection_mixin.py:307-504](file://las/connection_mixin.py#L307-L504)

### 消息处理与业务接口（MessageHandlerMixin）
- 健康状态
  - _handle_instrument_health_request()：返回自动化接口状态、仪器进程状态、LIS 连接状态、接口位置数、远程控制状态、锁归属、处理积压、采样延迟、在板/完成试管数。
- 测试库存
  - _handle_test_inventory_request()：返回测试项目总数与每个测试名称、可用计数、状态。
- 在线样本信息
  - _handle_onboard_sample_info_request()：返回在板样本数与样本ID列表，以及已移除样本数与ID列表。
  - send_onboard_sample_info_message()：统一的请求响应与广播通知方法。
- 耗材库存
  - _handle_consumable_inventory_request()：返回模块数与每个模块的耗材ID与状态。
- 传输状态
  - _handle_transfer_status_request()：返回指定接口位置的 Ready to Load 与 Return Ready Count。
- 队列管理
  - _handle_add_queue_request()：添加队列，返回命令状态。
  - _handle_skip_queue_request()：跳过队列，返回命令状态。
  - _handle_clear_queue_request()：清除队列，返回命令状态。
- 装载/卸载
  - _handle_load_unload_request()：装载/卸载请求处理，含样本ID长度验证（最大20字符）、载具锁定检查、重复请求检查、手动操作队列、超时处理、错误响应。
  - _send_load_unload_response()：发送装载/卸载响应，包含负载/卸载样本ID、状态、在板/完成计数、Ready to Load、Return Ready Count。
  - _send_load_unload_error_response()：发送错误响应，包含状态码与当前仪器状态。
  - 主动推送：send_transfer_status_response()、send_instrument_health_response()、send_test_inventory_response()、send_consumable_inventory_response()。
- 手动操作与并发
  - set_ui()/on_manual_operation_complete()：与 UI 集成，支持手动操作完成回调。
  - pending_requests：按接口位置（IP0/IP1）分离的待处理请求队列，避免请求互相影响。
  - _check_pending_request_timeout()：5分钟超时自动返回错误响应。

章节来源
- [handler_mixin.py:17-95](file://las/handler_mixin.py#L17-L95)
- [handler_mixin.py:96-164](file://las/handler_mixin.py#L96-L164)
- [handler_mixin.py:165-220](file://las/handler_mixin.py#L165-L220)
- [handler_mixin.py:221-282](file://las/handler_mixin.py#L221-L282)
- [handler_mixin.py:402-469](file://las/handler_mixin.py#L402-L469)
- [handler_mixin.py:470-525](file://las/handler_mixin.py#L470-L525)
- [handler_mixin.py:526-738](file://las/handler_mixin.py#L526-L738)
- [handler_mixin.py:739-951](file://las/handler_mixin.py#L739-L951)
- [handler_mixin.py:1012-1190](file://las/handler_mixin.py#L1012-L1190)
- [handler_mixin.py:1191-1246](file://las/handler_mixin.py#L1191-L1246)
- [handler_mixin.py:1247-1292](file://las/handler_mixin.py#L1247-L1292)
- [handler_mixin.py:1294-1353](file://las/handler_mixin.py#L1294-L1353)
- [handler_mixin.py:1355-1398](file://las/handler_mixin.py#L1355-L1398)
- [handler_mixin.py:1400-1451](file://las/handler_mixin.py#L1400-L1451)

### 协议常量与消息类型
- 消息类型常量（十六进制）
  - ACK: 0x0000
  - HANDSHAKE: 0x0001
  - KEEPALIVE: 0x0005
  - INSTRUMENT_HEALTH_REQUEST/RESPONSE: 0x0201/0x0202
  - TEST_INVENTORY_REQUEST/RESPONSE: 0x0203/0x0204
  - ONBOARD_SAMPLE_INFO_REQUEST/RESPONSE: 0x0207/0x0208
  - TRANSFER_STATUS_REQUEST/RESPONSE: 0x0209/0x020A
  - CONSUMABLE_INVENTORY_REQUEST/RESPONSE: 0x020B/0x020C
  - INITIALIZATION_COMPLETE: 0x020D
  - LOAD_UNLOAD_REQUEST/RESPONSE: 0x0303/0x0304
  - ADD_QUEUE_REQUEST/RESPONSE: 0x0401/0x0402
  - SKIP_QUEUE_REQUEST/RESPONSE: 0x0403/0x0404
  - CLEAR_QUEUE_REQUEST/RESPONSE: 0x0405/0x0406
- 会话状态常量
  - listening / initialization / connected

章节来源
- [constants.py:10-34](file://las/constants.py#L10-L34)
- [constants.py:36-41](file://las/constants.py#L36-L41)

### 错误码与返回码
- ACK/NACK 返回码
  - 0x00：ACK（消息被正确理解与接受）
  - 0x01：NACK（消息格式错误或内部字段不匹配）
  - 0x03：NACK（消息类型不受支持）
- 装载/卸载状态码（部分）
  - 0x01：成功
  - 0x02：错误：载具锁定中（Lock Carrier in place）
  - 0x03：错误：可解锁载具（OK to Unlock Carrier）
  - 0x04：无法执行命令：队列不匹配
  - 0x05：无法执行命令：接口位置离线
  - 0x06：跳过（Unload Skipped）
  - 0x07：无法执行命令：仪器跳过装载/卸载
  - 0x08：无法执行命令：不支持的样本ID（长度超过20字符）

章节来源
- [Atellica_Solution_LAS_Interface_Guide.md:177-192](file://Atellica_Solution_LAS_Interface_Guide.md#L177-L192)
- [Atellica_Solution_LAS_Interface_Guide.md:649-730](file://Atellica_Solution_LAS_Interface_Guide.md#L649-L730)
- [handler_mixin.py:765-774](file://las/handler_mixin.py#L765-L774)

### 调用流程示例

#### 握手与初始化流程
```mermaid
sequenceDiagram
participant LAS as "LAS 客户端"
participant Server as "LASServer"
participant Core as "AtellicaCore"
LAS->>Server : "Handshake 消息"
Server->>Server : "_process_message() 解析"
Server->>Server : "_handle_handshake()"
Server->>LAS : "ACK (返回序列号)"
Server->>LAS : "Handshake 响应"
Server->>Server : "_handle_ack() : 收到握手 ACK"
Server->>Server : "切换到初始化模式"
Server->>LAS : "Initialization Complete"
Server->>Server : "_handle_ack() : 收到初始化 ACK"
Server->>Server : "切换到连接模式"
```

图表来源
- [las.py:535-589](file://las/las.py#L535-L589)
- [las.py:590-645](file://las/las.py#L590-L645)
- [las.py:646-683](file://las/las.py#L646-L683)
- [las.py:294-358](file://las/las.py#L294-L358)
- [las.py:362-449](file://las/las.py#L362-L449)

#### 装载/卸载处理流程
```mermaid
sequenceDiagram
participant LAS as "LAS 客户端"
participant Server as "LASServer"
participant Handler as "MessageHandlerMixin"
participant Core as "AtellicaCore"
LAS->>Server : "Load/Unload 请求"
Server->>Server : "_process_message() 分发"
Server->>Handler : "_handle_load_unload_request()"
Handler->>Handler : "样本ID长度验证(≤20)"
Handler->>Handler : "载具锁定检查"
Handler->>Handler : "重复请求检查"
alt UI 可用
Handler->>Server : "等待手动操作"
Server->>Server : "pending_requests(IP0/IP1) 队列"
else UI 不可用
Handler->>Core : "process_load_unload()"
Core-->>Handler : "返回装载/卸载结果"
Handler->>LAS : "Load/Unload 响应"
end
```

图表来源
- [handler_mixin.py:739-951](file://las/handler_mixin.py#L739-L951)
- [handler_mixin.py:1020-1147](file://las/handler_mixin.py#L1020-L1147)

#### 队列管理流程
```mermaid
flowchart TD
Start(["收到队列请求"]) --> Parse["解析消息体<br/>接口位置/样本ID/优先级/管径等"]
Parse --> Validate{"参数有效?"}
Validate --> |否| SendNACK["发送 NACK"]
Validate --> |是| CallCore["调用核心模块<br/>add/skip/clear_queue"]
CallCore --> BuildResp["构建响应消息体"]
BuildResp --> SendResp["发送 Add/Skip/Clear 响应"]
SendResp --> End(["结束"])
SendNACK --> End
```

图表来源
- [handler_mixin.py:526-738](file://las/handler_mixin.py#L526-L738)

### 参数验证规则
- 样本ID长度：最大 20 字符；超过返回状态码 0x08（Unsupported Sample ID）。
- 载具占用类型：空载（Empty Carrier）时样本ID长度必须为 0；带管时必须提供样本ID。
- 接口位置：固定支持 IP0/IP1，状态检查与响应按接口位置分别处理。
- 管径字段：支持特定预定义值（如 0x52、0x82、0x96、0xA0），用于识别不同规格试管。

章节来源
- [Atellica_Solution_LAS_Interface_Guide.md:44-51](file://Atellica_Solution_LAS_Interface_Guide.md#L44-L51)
- [Atellica_Solution_LAS_Interface_Guide.md:504-511](file://Atellica_Solution_LAS_Interface_Guide.md#L504-L511)
- [handler_mixin.py:765-774](file://las/handler_mixin.py#L765-L774)

### 异常处理机制
- 协议异常
  - MessageParseError：消息长度不匹配。
  - ChecksumError：校验和不匹配。
- 通信异常
  - ConnectionTimeoutError：连接超时。
  - KeepAliveTimeoutError：Keep-Alive 超时。
- 连接重置
  - 超时/握手失败/初始化超时触发断连-重置-重启流程。
- 错误响应
  - NACK 返回码 0x01（消息格式错误）或 0x03（消息类型不受支持）。
  - 装载/卸载错误返回相应状态码（0x02/0x04/0x05/0x06/0x07/0x08）。

章节来源
- [exceptions.py:29-64](file://exceptions.py#L29-L64)
- [protocol_mixin.py:74-78](file://las/protocol_mixin.py#L74-L78)
- [connection_mixin.py:332-396](file://las/connection_mixin.py#L332-L396)
- [connection_mixin.py:418-449](file://las/connection_mixin.py#L418-L449)
- [connection_mixin.py:452-498](file://las/connection_mixin.py#L452-L498)

## 依赖关系分析
- LASServer 依赖
  - URAPProtocolMixin：协议解析与构建。
  - ConnectionMixin：连接生命周期与超时。
  - MessageHandlerMixin：业务消息处理。
  - AtellicaCore：设备状态、样本与队列管理。
- 核心数据模型
  - CarrierInfo、LockedCarrier、LoadUnloadResult、InstrumentHealth：用于队列、锁定、装载/卸载与健康状态的数据结构。

```mermaid
classDiagram
class LASServer {
+start()
+stop()
+set_ui(ui)
+on_manual_operation_complete(req)
+manual_eject_sample(sample_id, ip)
}
class URAPProtocolMixin {
+_parse_message(msg)
+_build_message(type, body, return_seq, track)
+_send_ack(conn, seq, code)
}
class ConnectionMixin {
+_keep_alive_loop(conn)
+_run_timeout_check()
+_disconnect_reset_and_restart(reason)
}
class MessageHandlerMixin {
+_handle_instrument_health_request(...)
+_handle_test_inventory_request(...)
+_handle_onboard_sample_info_request(...)
+_handle_consumable_inventory_request(...)
+_handle_transfer_status_request(...)
+_handle_add_queue_request(...)
+_handle_skip_queue_request(...)
+_handle_clear_queue_request(...)
+_handle_load_unload_request(...)
+send_onboard_sample_info_message(...)
}
class AtellicaCore {
+get_instrument_health()
+get_test_inventory()
+get_consumable_inventory()
+get_all_samples()
+process_load_unload(...)
+add_to_queue(...)
+skip_from_queue(...)
+clear_queue(...)
+manual_eject_sample(...)
}
LASServer --> URAPProtocolMixin
LASServer --> ConnectionMixin
LASServer --> MessageHandlerMixin
LASServer --> AtellicaCore
```

图表来源
- [las.py:18-167](file://las/las.py#L18-L167)
- [protocol_mixin.py:14-148](file://las/protocol_mixin.py#L14-L148)
- [connection_mixin.py:14-132](file://las/connection_mixin.py#L14-L132)
- [handler_mixin.py:14-15](file://las/handler_mixin.py#L14-L15)
- [models.py:59-108](file://core/models.py#L59-L108)

章节来源
- [las.py:18-167](file://las/las.py#L18-L167)
- [models.py:59-108](file://core/models.py#L59-L108)

## 性能考虑
- 并发模型
  - 每个连接独立线程处理，避免阻塞其他连接。
  - Keep-Alive 与超时检查分别在独立线程中运行，降低主消息循环压力。
- 消息跟踪与重试
  - 待处理消息跟踪（pending_messages）与重试计数（retry_counts）确保可靠性，同时避免重复发送。
- 主动推送节流
  - 仪器健康、测试库存、耗材库存、传输状态等主动消息按需发送，避免频繁推送造成拥塞。
- 资源管理
  - 连接断开自动清理，避免资源泄漏。
  - 序列号循环递增，避免溢出。

章节来源
- [connection_mixin.py:17-85](file://las/connection_mixin.py#L17-L85)
- [connection_mixin.py:307-407](file://las/connection_mixin.py#L307-L407)
- [handler_mixin.py:1247-1292](file://las/handler_mixin.py#L1247-L1292)
- [handler_mixin.py:1294-1353](file://las/handler_mixin.py#L1294-L1353)
- [handler_mixin.py:1355-1398](file://las/handler_mixin.py#L1355-L1398)
- [handler_mixin.py:1400-1451](file://las/handler_mixin.py#L1400-L1451)

## 故障排查指南
- 握手失败
  - 现象：连接建立后超过握手超时未收到 Handshake。
  - 处理：检查 LAS 客户端是否正确发送 Handshake；查看日志中握手超时记录；触发断连-重置-重启。
- 初始化超时
  - 现象：进入初始化状态后超过超时未完成初始化。
  - 处理：确认 Clear Queue、Instrument Health、Test Inventory、Onboard Sample Info、Transfer Status、Consumable Inventory 请求均已正确返回；触发断连-重置-重启并重置序列号。
- Keep-Alive 失败
  - 现象：Keep-Alive 超过最大重试次数。
  - 处理：检查网络连通性；触发断连-重置-重启。
- 装载/卸载错误
  - 现象：返回状态码 0x02/0x04/0x05/0x06/0x07/0x08。
  - 处理：检查样本ID长度与字符集、载具锁定状态、接口位置状态；必要时手动操作完成或重试。
- 日志定位
  - 使用原始数据日志（log_las_raw）与普通日志（log_las）定位消息收发与异常点。

章节来源
- [connection_mixin.py:332-396](file://las/connection_mixin.py#L332-L396)
- [connection_mixin.py:418-449](file://las/connection_mixin.py#L418-L449)
- [connection_mixin.py:452-498](file://las/connection_mixin.py#L452-L498)
- [handler_mixin.py:765-805](file://las/handler_mixin.py#L765-L805)
- [README.md:52-58](file://README.md#L52-L58)

## 结论
LAS 通信 API 通过 LASServer 与三大混入类实现了完整的 uRAP 协议服务端能力，涵盖握手、初始化、连接状态管理、消息处理、超时与重试、主动推送、装载/卸载与队列管理等核心功能。结合严格的参数验证、完善的错误码体系与健壮的异常处理机制，能够满足实验室自动化系统与 Atellica Solution 模拟器之间的稳定通信需求。集成方可依据本文档的接口规范、消息格式与流程示例快速对接。

## 附录

### 协议配置项（摘要）
- 握手与初始化
  - 握手重试周期：30 秒
  - 握手响应超时：20 秒
  - 握手超时：60 秒
  - 初始化等待期：30 秒
  - 初始化完成超时：30 秒
- Keep-Alive
  - 无活动超时：15 秒
  - Keep-Alive 间隔：15 秒
- 响应超时（部分）
  - 仪器健康：20 秒
  - 测试库存：20 秒
  - 在线样本信息：20 秒
  - 传输状态：20 秒
  - 队列操作：20 秒
  - 装载/卸载：600 秒（10 分钟）
  - 耗材库存：20 秒
- 重试与超时
  - ACK/NACK 超时：1 秒
  - 最大 ACK 重试：5 次
  - 最大 NACK 重试：3 次
  - 装载/卸载请求超时：600 秒（10 分钟）

章节来源
- [Atellica_Solution_LAS_Interface_Guide.md:175-176](file://Atellica_Solution_LAS_Interface_Guide.md#L175-L176)
- [Atellica_Solution_LAS_Interface_Guide.md:464-469](file://Atellica_Solution_LAS_Interface_Guide.md#L464-L469)
- [Atellica_Solution_LAS_Interface_Guide.md:470-475](file://Atellica_Solution_LAS_Interface_Guide.md#L470-L475)
- [Atellica_Solution_LAS_Interface_Guide.md:476-484](file://Atellica_Solution_LAS_Interface_Guide.md#L476-L484)
- [las.py:54-79](file://las/las.py#L54-L79)