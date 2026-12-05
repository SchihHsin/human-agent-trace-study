# 人—Agent 协作轨迹回放工具

面向赛后访谈，将参与者明确选择的会话转成可本地查看的时间线和事件 JSON，辅助回忆委派、介入、工具执行和验收。原始会话由脚本在本机处理，不联网、不调用模型；输出仍需参与者逐项检查。保留旧工具输出的具体工具、资源类别、域名、脱敏链接路径、脱敏搜索词、结果链接、状态、失败类别、耗时、字节数、连续调用标记和会话字段；新增用户消息、Agent 消息以及工具调用与返回节点。默认不导出对话正文；经参与者选择可生成本地审阅页并手动选择消息分享。

## 本地准备

Python 3.9 或更新版本；无需安装第三方包。从仓库根目录运行。工具只处理明确提供的文件，不自动扫描电脑。输出目录应位于仓库之外、空的专用文件夹，不应提交到 Git。

先体验可打开 [`examples/demo/timeline.html`](examples/demo/timeline.html)；要体验对话勾选，可打开 [`examples/demo/message-review-example.html`](examples/demo/message-review-example.html)。示例中的事件和消息均为虚构内容。

### 指定原始会话

选择一份本机保留的 Codex CLI 或 Claude Code JSONL 会话；路径可通过文件管理器拖进终端。仅导出该文件中的已识别事件：

```bash
python3 scripts/trace_study.py raw --format codex --input /path/to/selected-session.jsonl --output /path/to/new-export-folder
```

Claude Code 将 `--format codex` 换为 `--format claude`。OpenCode 支持旧工具可处理的单个工具事件 JSON，使用 `--format opencode`；OpenCode 用户 / Agent 消息结构尚未实现，批量提取请用下方旧工具命令。各平台格式可能随版本变化；新增的消息节点只用合成样例验证过，真实样本须在参与者本机试用并检查覆盖。加 `--domain-only` 可以沿用旧工具的目标链接仅保留域名选项。

### 选择要分享的对话片段

仅当参与者希望在本机审阅消息正文时，在上述命令末尾增加 `--review-messages`，并指定一个新的输出目录。该选项会额外生成 `message-review-private.html`：其中包含所选会话的未脱敏开发者消息和 Agent 正文，**不得直接分享、上传、提交 Git 或交给 Agent 读取**。它只在本机使用。普通 `events.json`、`timeline.html` 和旧版输出仍不含这些消息正文。

```bash
python3 scripts/trace_study.py raw --format codex --input /path/to/selected-session.jsonl --output /path/to/new-export-folder --review-messages
```

打开私密审阅页后，参与者可以：填写题目、负责部分与结果；找到关键消息，在输入框中自行删除不愿分享的内容，逐条勾选愿意分享的消息；补充手动编辑、询问队友等日志外动作，并填写可另行提供的截图或文件名；最后点击“下载研究记录 JSON”。下载的 `interview-notes.json` 包含任务信息、事件备注、手工事件和**仅勾选的**消息。此文件不自动脱敏，分享前逐项检查。页面不会上传信息，刷新或关闭前请下载。附件字段只记名称，不读取或打包文件，附件需单独选择分享。

### 使用旧工具的脱敏 JSON

先列出会话及调用数，不输出查询词或来源：

```bash
python3 scripts/trace_study.py list --input /path/to/trace_events_redacted.json
```

从列表选择一个会话，再生成时间线。可重复 `--session` 来合并多个会话；这样仅表示同一个导出，不自动声称它们属于同一任务。

```bash
python3 scripts/trace_study.py legacy --input /path/to/trace_events_redacted.json --session SESSION_ID --output /path/to/new-export-folder
```

输出 `events.json`、离线的 `timeline.html`，以及原格式的 `trace_events_redacted.json` 和 `trace_summary.md`。前者包含人机事件，工具调用内的 `legacy_metadata` 保留旧字段；后者可继续用于原有分析。旧格式输入的所有字段逐项保留，包括未来增加的字段。时间线可展开来源、检索、状态与耗时，并按事件填写访谈备注、下载备注 JSON。浏览器中的草稿仅存在当前页面，刷新前应下载。导出内容含搜索词和链接等信息，脱敏规则不能保证完全无敏感内容，分享前请参与者逐项检查所有文件；`timeline.html` 内嵌了事件内容。

## 保留旧工具完整工作流

旧工具以 `scripts/legacy_redactor.py` 原样保留，可使用原来的 `--source`、`--input`、`--days`、`--ascend-only`、`--domain-only`、`--external-only` 和 `--out` 参数。例如仅在参与者授权扫描的范围内执行：

```bash
python3 scripts/legacy_redactor.py --source auto --ascend-only --out /path/to/export-folder
```

该命令和原版一样可能扫描多个本地会话，仅在参与者明确选择此范围时使用；只需单一赛题时优先使用上方指定文件的命令。若消息解析和旧工具解析得到的工具调用无法逐条对应，新工具不猜测关联，仍会在独立旧格式 JSON 中保留全部旧事件并提示检查。

## 回放问题

从一次具体委派、一次中断或调整、一次验收开始，问：当时目标是什么？人和 Agent 分别做了什么？结果是什么？为什么决定继续或调整？下一步交给谁？保留未观察到或不记得的情况；经参与者选择再保存补充说明。

## 范围与限制

工具调用不等于人机交接，结果返回不等于任务成功。原始日志不一定包含手动编辑、其他窗口、用户注意力、真实工时或隐含决策。旧版 Trace Redactor 只保留工具事件，不能恢复消息和独立的结果时间；其 `status`、失败分类和连续调用标记为旧工具启发式结果，须人工核实。工具不会自动输出分享用的聊天正文、时长比例、责任归属或因果结论；选中的消息可能由参与者编辑，不能当成未经修改的逐字引用。

本项目借鉴 [trace-redactor-skill](https://github.com/SchihHsin/trace-redactor-skill) 的本地处理思路及其已脱敏 JSON 格式；不将真实数据放入仓库。项目的合成样例位于 `examples/`。
