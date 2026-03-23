# LIS 通信 API

<cite>
**本文档引用的文件**
- [lis.py](file://lis/lis.py)
- [constants.py](file://lis/constants.py)
- [connection_mixin.py](file://lis/connection_mixin.py)
- [protocol_mixin.py](file://lis/protocol_mixin.py)
- [config.py](file://config/config.py)
- [core.py](file://core/core.py)
- [models.py](file://core/models.py)
- [main.py](file://main.py)
- [config.json](file://config.json)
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
本文件为 LIS 通信 API 的技术文档，面向需要集成医院实验室信息系统（LIS）的开发者。文档围绕 LISClient 类展开，系统性说明其公共接口、ASTM 协议实现、连接建立、消息发送与接收、结果发送与查询、工单查询与患者信息处理、协议常量与消息格式、数据编码、通信流程、连接管理策略、超时与重连机制、数据缓存策略、并发处理能力等。文档同时提供可视化图示与流程图，帮助读者快速理解并正确集成。

## 项目结构
该项目采用模块化设计，LIS 功能位于独立模块中，并通过混入类实现协议与连接管理的解耦。核心模块提供样本处理与状态管理，配置模块提供统一的配置读取与持久化。

```mermaid
graph TB
subgraph "LIS模块"
LISClient["LISClient<br/>公共API与状态管理"]
ConnMix["ConnectionMixin<br/>连接生命周期"]
ProtoMix["ASTMProtocolMixin<br/>消息构建/解析"]
Consts["constants.py<br/>协议常量"]
end
subgraph "核心模块"
Core["AtellicaCore<br/>样本/队列/工作流"]
Models["models.py<br/>数据模型"]
end
subgraph "配置与入口"
ConfigMgr["ConfigManager<br/>配置读取/持久化"]
Main["main.py<br/>应用入口"]
CfgJson["config.json<br/>默认配置"]
end
LISClient --> ConnMix
LISClient --> ProtoMix
LISClient --> Core
Core --> Models
Main --> LISClient
Main --> Core
Main --> ConfigMgr
ConfigMgr --> CfgJson
LISClient --> Consts
```

**图表来源**
- [lis.py:15-368](file://lis/lis.py#L15-L368)
- [connection_mixin.py:12-302](file://lis/connection_mixin.py#L12-L302)
- [protocol_mixin.py:10-590](file://lis/protocol_mixin.py#L10-L590)
- [constants.py:8-39](file://lis/constants.py#L8-L39)
- [core.py:31-667](file://core/core.py#L31-L667)
- [models.py:59-108](file://core/models.py#L59-L108)
- [config.py:11-254](file://config/config.py#L11-L254)
- [main.py:19-98](file://main.py#L19-L98)

**章节来源**
- [main.py:19-98](file://main.py#L19-L98)
- [config.py:11-254](file://config/config.py#L11-L254)

## 核心组件
- LISClient：LIS 客户端主体，继承自连接与协议混入类，提供公共 API（工单查询、结果发送、错误回调设置等），并维护连接状态、接收缓冲、响应缓存与待发送结果缓存。
- ConnectionMixin：负责 TCP 连接生命周期管理，包括连接循环、接收线程、状态检查与超时处理。
- ASTMProtocolMixin：负责 ASTM 协议消息的构建（查询与结果）、解析与校验和计算。
- constants.py：定义 ASTM 控制字符、分隔符、记录类型等协议常量。
- AtellicaCore：核心模拟逻辑，负责样本接收、测试验证、结果生成与回调通知，同时维护 LIS 连接状态。

**章节来源**
- [lis.py:15-368](file://lis/lis.py#L15-L368)
- [connection_mixin.py:12-302](file://lis/connection_mixin.py#L12-L302)
- [protocol_mixin.py:10-590](file://lis/protocol_mixin.py#L10-L590)
- [constants.py:8-39](file://lis/constants.py#L8-L39)
- [core.py:31-667](file://core/core.py#L31-L667)

## 架构总览
LISClient 通过 ConnectionMixin 维护与 LIS 服务器的 TCP 连接；通过 ASTMProtocolMixin 实现 ASTM 协议的消息构建与解析；通过 AtellicaCore 完成样本接收、测试验证与结果生成。配置管理器提供统一的配置读取与持久化。

```mermaid
classDiagram
class LISClient {
+start()
+stop()
+get_apply(barcode) list
+send_result(barcode, test_items) tuple
+generate_results(apply_items, barcode) str
+set_error_callback(callback)
-_receive_sample(sample_id, tests, patient_info)
-_send_pending_results()
-_send_message(message_or_barcode)
-_process_message(message)
-_build_result_message(sample_info)
-_build_query_message(barcode)
-_get_test_name(test_code) str
}
class ConnectionMixin {
+start()
+stop()
-_connect_loop()
-_connect() bool
-_receive_data()
-_state_check_loop()
-_send_message(message_or_barcode)
-_send_ack()
}
class ASTMProtocolMixin {
-_send_ack()
-_process_buffer_with_eot()
-_process_message(message)
-_handle_header_record(fields)
-_parse_patient_record(fields) dict
-_parse_order_record(fields) dict
-_build_result_message(sample_info)
-_build_query_message(barcode)
-_get_test_name(test_code) str
}
class AtellicaCore {
+set_lis_client(lis_client)
+receive_sample(sample_id, tests, patient_info) bool
+register_result_callback(callback)
+get_sample_info(sample_id) dict
}
LISClient --|> ConnectionMixin
LISClient --|> ASTMProtocolMixin
LISClient --> AtellicaCore : "调用/回调"
```

**图表来源**
- [lis.py:15-368](file://lis/lis.py#L15-L368)
- [connection_mixin.py:12-302](file://lis/connection_mixin.py#L12-L302)
- [protocol_mixin.py:10-590](file://lis/protocol_mixin.py#L10-L590)
- [core.py:187-293](file://core/core.py#L187-L293)

## 详细组件分析

### LISClient 公共接口
- start()/stop()：启动/停止客户端，分别启动连接循环与状态检查线程，停止时关闭套接字并清理状态。
- get_apply(barcode)：向 LIS 查询工单，返回“测试代码 - 测试名称”格式的申请项目列表。内部使用响应缓存与超时等待机制。
- send_result(barcode, test_items)：发送结果到 LIS。若未连接或状态非空闲，则缓存结果并在连接恢复后自动发送。
- generate_results(apply_items, barcode)：根据申请项目生成随机结果文本，便于本地调试与展示。
- set_error_callback(callback)：设置错误回调，用于通知 UI 条码不一致等错误。

**章节来源**
- [lis.py:144-368](file://lis/lis.py#L144-L368)

### 连接管理与状态机
- 连接循环：后台线程持续尝试连接，连接成功后启动接收线程；失败则按重连间隔重试。
- 接收线程：设置短超时定期检查连接状态，接收数据后解析缓冲区，识别 ENQ/EOT 并发送 ACK。
- 状态机：维护发送/接收/空闲三种状态，超过一定无活动时间自动回到空闲。
- 缓冲与并发：使用连接锁保护发送，使用接收缓冲累积数据，使用响应缓存与待发送结果缓存提升可靠性。

```mermaid
sequenceDiagram
participant App as "应用"
participant LIS as "LISClient"
participant Conn as "ConnectionMixin"
participant Proto as "ASTMProtocolMixin"
participant Core as "AtellicaCore"
App->>LIS : 调用 get_apply(barcode)
LIS->>Conn : 检查连接状态
alt 未连接
LIS-->>App : 返回空列表
else 已连接
LIS->>Proto : 构建查询消息
LIS->>Conn : 发送 ENQ + 消息 + EOT
Conn-->>LIS : 发送成功
LIS->>Conn : 等待响应最多5秒
Conn-->>LIS : 接收数据并解析
LIS->>LIS : 写入响应缓存
LIS-->>App : 返回申请项目列表
end
```

**图表来源**
- [lis.py:144-212](file://lis/lis.py#L144-L212)
- [connection_mixin.py:49-73](file://lis/connection_mixin.py#L49-L73)
- [protocol_mixin.py:480-573](file://lis/protocol_mixin.py#L480-L573)

**章节来源**
- [connection_mixin.py:15-302](file://lis/connection_mixin.py#L15-L302)

### ASTM 协议实现
- 控制字符与分隔符：ENQ、ACK、NAK、EOT、STX、ETX、ETB、CR、LF；记录/字段/组件/重复/转义分隔符。
- 记录类型：Header、Patient、Order、Result、Comment、Terminator、Query。
- 消息构建：
  - 查询消息：包含 Header 与 Query 记录，终止记录，STX/ETX/校验和。
  - 结果消息：包含 Header、Patient、Order、Manufacturer、Result、Comment、Terminator，STX/ETX/校验和。
- 消息解析：过滤功能字符与校验和，按记录类型解析患者信息、订单与测试请求，校验条码一致性，触发样本接收与缓存。

```mermaid
flowchart TD
Start(["接收数据"]) --> CheckEOT{"包含EOT?"}
CheckEOT --> |是| SplitMsg["提取完整消息<br/>移除EOT"]
CheckEOT --> |否| WaitMore["继续接收"]
SplitMsg --> Filter["过滤功能字符/ETX后校验和"]
Filter --> SplitRec["按记录分隔符拆分"]
SplitRec --> ParseHdr["解析头记录"]
ParseHdr --> ParsePat["解析患者记录"]
ParsePat --> ParseOrd["解析订单记录"]
ParseOrd --> CheckQ{"是否查询响应?"}
CheckQ --> |是| SaveApply["写入响应缓存"]
CheckQ --> |否| SaveApply
SaveApply --> ParseTer["解析终止记录"]
ParseTer --> Receive["接收样本并验证测试"]
Receive --> End(["完成"])
```

**图表来源**
- [protocol_mixin.py:25-207](file://lis/protocol_mixin.py#L25-L207)

**章节来源**
- [constants.py:8-39](file://lis/constants.py#L8-L39)
- [protocol_mixin.py:208-590](file://lis/protocol_mixin.py#L208-L590)

### 数据结构与缓存策略
- 响应缓存：以条码为键，存储查询响应的测试列表，避免重复查询。
- 待发送结果缓存：在未连接或状态非空闲时缓存结果，连接恢复后批量发送。
- 线程安全：使用锁保护响应缓存与待发送结果缓存，避免并发冲突。

**章节来源**
- [lis.py:54-61](file://lis/lis.py#L54-L61)
- [connection_mixin.py:239-302](file://lis/connection_mixin.py#L239-L302)

### 错误处理与超时机制
- 连接超时：接收线程设置短超时以便定期检查连接状态；异常时断开连接并重置状态。
- 发送超时：发送前检查状态与连接，失败时尝试发送 EOT 并回到空闲状态。
- 查询超时：get_apply 等待最多 5 秒，超时返回空列表。
- 条码不一致：解析订单记录时校验样本 ID 与查询条码，不一致时记录错误并回调 UI。

**章节来源**
- [connection_mixin.py:169-204](file://lis/connection_mixin.py#L169-L204)
- [protocol_mixin.py:140-207](file://lis/protocol_mixin.py#L140-L207)

### 并发处理能力
- 多线程模型：连接循环、接收线程、状态检查线程均为守护线程，避免阻塞主线程退出。
- 锁保护：发送与缓存操作使用锁，保证多线程下的数据一致性。
- 状态机：通过状态切换避免并发发送与接收冲突。

**章节来源**
- [connection_mixin.py:25-32](file://lis/connection_mixin.py#L25-L32)
- [lis.py:44-48](file://lis/lis.py#L44-L48)

## 依赖关系分析

```mermaid
graph LR
ConfigMgr["ConfigManager"] --> LISClient
ConfigMgr --> Core
LISClient --> Core
LISClient --> Consts["ASTMConstants"]
LISClient --> ConnMix["ConnectionMixin"]
LISClient --> ProtoMix["ASTMProtocolMixin"]
Core --> Models["Models"]
```

**图表来源**
- [config.py:11-254](file://config/config.py#L11-L254)
- [lis.py:18-368](file://lis/lis.py#L18-L368)
- [core.py:34-111](file://core/core.py#L34-L111)
- [models.py:59-108](file://core/models.py#L59-L108)

**章节来源**
- [config.py:207-237](file://config/config.py#L207-L237)
- [main.py:50-55](file://main.py#L50-L55)

## 性能考虑
- 连接与接收：短超时接收避免长时间阻塞，提高对连接断开的敏感度。
- 发送节流：批量发送待缓存结果时添加短暂延迟，避免过快发送导致 LIS 抖动。
- 缓存命中：响应缓存减少重复查询，待发送结果缓存避免丢包。
- 线程开销：单接收线程与状态检查线程降低线程数量，避免过多上下文切换。

[本节为一般性建议，不直接分析具体文件]

## 故障排查指南
- 无法连接 LIS：检查主机与端口配置，确认服务端可达；查看连接循环日志与错误回调。
- 查询无响应：确认 LIS 是否返回查询响应；检查 get_apply 超时与响应缓存是否被清理。
- 结果发送失败：检查客户端状态与连接状态；查看待发送结果缓存是否堆积。
- 条码不一致：关注错误回调输出，核对查询条码与订单样本 ID 是否一致。
- 日志定位：使用 LIS 通讯日志通道查看 S/R 标识的发送与接收详情。

**章节来源**
- [connection_mixin.py:50-73](file://lis/connection_mixin.py#L50-L73)
- [protocol_mixin.py:140-207](file://lis/protocol_mixin.py#L140-L207)
- [lis.py:176-212](file://lis/lis.py#L176-L212)

## 结论
LISClient 通过混入类实现了清晰的职责分离，结合连接管理、协议解析与核心业务逻辑，提供了稳定可靠的 ASTM 协议通信能力。其缓存与重连机制、超时与状态机设计，使其适用于不稳定网络环境下的 LIS 集成场景。开发者可基于本文档提供的接口规范与流程图，快速完成与医院 LIS 的对接与数据交换。

[本节为总结性内容，不直接分析具体文件]

## 附录

### 协议常量与消息格式规范
- 控制字符与分隔符：参见 ASTMChars、ASTMSeparators。
- 记录类型：Header、Patient、Order、Result、Comment、Terminator、Query。
- 查询消息：包含 Header 与 Query 记录，终止记录，STX/ETX/校验和。
- 结果消息：包含 Header、Patient、Order、Manufacturer、Result、Comment、Terminator，STX/ETX/校验和。

**章节来源**
- [constants.py:8-39](file://lis/constants.py#L8-L39)
- [protocol_mixin.py:480-590](file://lis/protocol_mixin.py#L480-L590)

### 配置项说明
- LIS 主机与端口：用于建立 TCP 连接。
- 结果延迟：样本接收后等待生成结果的时间。
- 重连间隔：连接失败后的重试间隔。
- 最大连接数：预留配置项。

**章节来源**
- [config.py:69-74](file://config/config.py#L69-L74)
- [config.json:40-43](file://config.json#L40-L43)

### 公共 API 规范摘要
- get_apply(barcode)：返回“测试代码 - 测试名称”的申请项目列表。
- send_result(barcode, test_items)：发送结果，返回成功状态与消息。
- generate_results(apply_items, barcode)：生成随机结果文本。
- set_error_callback(callback)：设置错误回调函数。

**章节来源**
- [lis.py:144-368](file://lis/lis.py#L144-L368)