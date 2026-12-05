# 人—Agent 协作轨迹回放工具

面向赛后访谈，将参与者明确选择的会话转成可本地查看的时间线和事件 JSON，辅助回忆委派、介入、工具执行和验收。原始会话由脚本在本机处理，不联网、不调用模型；输出仍需参与者逐项检查。单次导出不包含消息正文、命令、路径、搜索词、URL 或代码。

## 本地准备

Python 3.9 或更新版本；无需安装第三方包。从仓库根目录运行。工具只处理明确提供的文件，不自动扫描电脑。输出目录应位于仓库之外、空的专用文件夹，不应提交到 Git。

先体验可打开 [`examples/demo/timeline.html`](examples/demo/timeline.html)；其中所有事件均为虚构样例。

### 指定原始会话

选择一份本机保留的 Codex CLI 或 Claude Code JSONL 会话；路径可通过文件管理器拖进终端。仅导出该文件中的已识别事件：

```bash
python3 scripts/trace_study.py raw --format codex --input /path/to/selected-session.jsonl --output /path/to/new-export-folder
```

Claude Code 将 `--format codex` 换为 `--format claude`。各平台格式可能随版本变化：只有用合成样例验证过的记录结构受支持；真实样本须在参与者本机试用并检查覆盖。OpenCode 原始会话尚未实现；目前仅可导入旧工具导出的 OpenCode 事件。

### 使用旧工具的脱敏 JSON

先列出会话及调用数，不输出查询词或来源：

```bash
python3 scripts/trace_study.py list --input /path/to/trace_events_redacted.json
```

从列表选择一个会话，再生成时间线。可重复 `--session` 来合并多个会话；这样仅表示同一个导出，不自动声称它们属于同一任务。

```bash
python3 scripts/trace_study.py legacy --input /path/to/trace_events_redacted.json --session SESSION_ID --output /path/to/new-export-folder
```

输出 `events.json` 和离线的 `timeline.html`。前者包含机器可读事件；后者可以按事件填写访谈备注、下载备注 JSON。浏览器中的草稿仅存在当前页面，刷新前应下载，内容由填写者决定。分享前逐项检查导出和备注；JSON、时间戳、会话数量及备注均可能泄露信息。`timeline.html` 内嵌的事件与 `events.json` 相同。

## 回放问题

从一次具体委派、一次中断或调整、一次验收开始，问：当时目标是什么？人和 Agent 分别做了什么？结果是什么？为什么决定继续或调整？下一步交给谁？保留未观察到或不记得的情况；经参与者选择再保存补充说明。

## 范围与限制

工具调用不等于人机交接，结果返回不等于任务成功。原始日志不一定包含手动编辑、其他窗口、用户注意力、真实工时或隐含决策。旧版 Trace Redactor 只保留工具事件，不能恢复消息和独立的结果时间；其 `status` 为旧工具启发式结果，须人工核实。新工具不会自动输出聊天文本、摘要、时长比例、责任归属或因果结论。

本项目借鉴 [trace-redactor-skill](https://github.com/SchihHsin/trace-redactor-skill) 的本地处理思路及其已脱敏 JSON 格式；不将真实数据放入仓库。项目的合成样例位于 `examples/`。
