# 事件格式 v1

导出 JSON 顶层为 `schema_version`、`source_type`、`coverage`、`sessions`、`events`。一个事件包含：

| 字段 | 含义 |
| --- | --- |
| `id` | 导出内稳定编号；无原始身份含义 |
| `session` | 会话别名；不包含原始路径 |
| `order` | 在该输入记录中观察到的顺序；并发调用可能交错 |
| `timestamp` | 原始事件时间；缺失时为 null，不推断时区 |
| `event_type` | `user_message`、`assistant_message`、`tool_call`、`tool_result`、`tool_event` |
| `tool_category` | 辅助归类：search、fetch、shell、edit、read、other 或 null |
| `status` | success、error、unknown 或 null；仅在已有明确标志时填写 |
| `related_event` | 与其对应的调用事件编号，找不到时为 null |
| `evidence` | `log` 或 `legacy_extraction`；不代表意图或研究解释 |
| `message_text` | 可识别的开发者或 Agent 消息正文，默认原样导出；可能包含代码、身份信息和凭据。旧版 JSON 无法恢复此字段。 |
| `legacy_metadata` | 旧工具输出的完整原始事件字段；包含具体工具、脱敏搜索词、来源、结果链接、状态、错误、耗时与重试标记。两种解析结果不能确定匹配时不猜测关联，完整信息仍在旧格式 JSON 中。 |

旧版工具输出每条为工具调用汇总：时间通常是调用时间，结果和时间可能由提取脚本合并，无法恢复独立的结果发生时间；因此映射为 `tool_event`。旧版状态来自其启发式判断，并非人工验证。`coverage` 记录不支持的消息、隐式操作、缺失结果和格式版本；不推断任务完成、交接、责任或因果。

HTML 允许本地填写访谈备注并下载为独立 JSON。备注来源可标记为参与者回忆、参与者展示的材料、研究者解释或不确定。备注和关联事件是参与者或研究者添加的内容，可能包含敏感信息，应人工检查；它们不会自动修改原始事件文件，也不会自动上传。

研究记录 `interview-notes.json` 使用 `schema_version: 1.1`：`task` 保存自填名称、负责部分、结果和本次导出包含的会话；`notes` 保存事件 ID、备注及来源；`manual_events` 保存自填位置、参与者、描述、来源和附件引用。手工事件位置、附件引用均为文本而非自动校验，附件文件需单独提供。消息正文随 `events.json` 一次性导出，无需勾选。
