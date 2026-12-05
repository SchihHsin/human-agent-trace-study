#!/usr/bin/env python3
"""Export explicitly selected local sessions as a minimal, reviewable timeline."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
import legacy_redactor

ROOT = Path(__file__).resolve().parents[1]


def category(name):
    name = str(name).lower()
    for label, words in (
        ('search', ('websearch', 'web_search', 'search_web')),
        ('fetch', ('webfetch', 'web_fetch', 'fetch', 'browser')),
        ('edit', ('apply_patch', 'edit', 'write_file')),
        ('read', ('read_file', 'readfile')),
        ('shell', ('bash', 'shell', 'exec_command', 'run_command', 'terminal')),
    ):
        if any(w in name for w in words):
            return label
    return 'other'


def normalized_status(value):
    if value in ('success', 'completed', 'done', 'ok'):
        return 'success'
    if value in ('error', 'failed', 'empty_or_blocked'):
        return 'error'
    return 'unknown'


def event(events, session, ts, kind, tool=None, status=None, link=None, evidence='log'):
    ident = f'e{len(events)+1:06d}'
    events.append({'id': ident, 'session': session, 'order': sum(e['session'] == session for e in events)+1,
                   'timestamp': ts if isinstance(ts, str) and re.fullmatch(r'\d{4}-\d\d-\d\dT[0-9:.]+(?:Z|[+-]\d\d:\d\d)?', ts) else None,
                   'event_type': kind, 'tool_category': tool, 'status': status,
                   'related_event': link, 'evidence': evidence})
    return ident


def read_jsonl(path):
    with path.open(encoding='utf-8') as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                raise ValueError(f'输入第 {line_no} 行不是有效 JSON；未生成导出。') from None
            if not isinstance(obj, dict):
                raise ValueError(f'输入第 {line_no} 行不是 JSON 对象；未生成导出。')
            yield obj


def message_text(content, allowed):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(b.get('text', '') for b in content if isinstance(b, dict) and b.get('type') in allowed and isinstance(b.get('text'), str))
    return ''


def parse_raw(path, fmt, review_messages=False):
    events, pending, messages = [], {}, {}
    unsupported = 0
    session = 'session-1'
    for obj in read_jsonl(path):
        ts = obj.get('timestamp')
        if fmt == 'codex':
            # Only response_item contains canonical user/assistant messages;
            # event_msg duplicates these in some Codex versions.
            if obj.get('type') != 'response_item':
                unsupported += 1
                continue
            p = obj.get('payload') or {}
            if not isinstance(p, dict):
                unsupported += 1
                continue
            kind, role = p.get('type'), p.get('role')
            if kind == 'message' and role in ('user', 'assistant'):
                ident = event(events, session, ts, f'{role}_message')
                if review_messages and p.get('phase') != 'analysis':
                    txt = message_text(p.get('content'), ('input_text', 'output_text', 'text'))
                    if txt:
                        messages[ident] = txt
            elif kind in ('function_call', 'custom_tool_call', 'web_search_call'):
                ident = event(events, session, ts, 'tool_call', category(p.get('name') or kind))
                call_id = p.get('call_id') or p.get('id')
                if call_id:
                    pending[str(call_id)] = ident
            elif kind in ('function_call_output', 'custom_tool_call_output'):
                # Do not interpret text output as proof of success or failure.
                event(events, session, ts, 'tool_result', status='unknown', link=pending.get(str(p.get('call_id') or p.get('id') or '')))
            else:
                unsupported += 1
        else:
            msg = obj.get('message')
            if not isinstance(msg, dict):
                unsupported += 1
                continue
            role, content = msg.get('role'), msg.get('content')
            if isinstance(content, str):
                if role in ('user', 'assistant') and content:
                    ident = event(events, session, ts, f'{role}_message')
                    if review_messages:
                        messages[ident] = content
                continue
            if not isinstance(content, list):
                unsupported += 1
                continue
            # Adjacent text blocks are one message, never emit thought content.
            has_message = any(isinstance(b, dict) and b.get('type') == 'text' for b in content)
            if has_message and role in ('user', 'assistant'):
                ident = event(events, session, ts, f'{role}_message')
                if review_messages:
                    messages[ident] = message_text(content, ('text',))
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get('type') == 'tool_use':
                    ident = event(events, session, ts, 'tool_call', category(block.get('name', '')))
                    if block.get('id'):
                        pending[str(block['id'])] = ident
                elif block.get('type') == 'tool_result':
                    status = 'error' if block.get('is_error') is True else 'unknown'
                    event(events, session, ts, 'tool_result', status=status, link=pending.get(str(block.get('tool_use_id', ''))))
    if not events:
        raise ValueError('没有识别到受支持的事件。请检查所选格式和会话版本。')
    return events, unsupported, messages


def read_legacy(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, list) or not all(isinstance(e, dict) and 'session_hash' in e for e in data):
        raise ValueError('输入应为旧版工具的事件 JSON 数组。')
    return data


def parse_legacy(data, selected):
    by_id = {key: f'session-{i+1}' for i, key in enumerate(selected)}
    found = {str(e['session_hash']) for e in data}
    missing = set(selected) - found
    if missing:
        raise ValueError('部分所选会话不存在；请先使用 list 检查。')
    events = []
    for e in data:
        sid = str(e['session_hash'])
        if sid not in by_id:
            continue
        event(events, by_id[sid], e.get('timestamp'), 'tool_event', category(e.get('tool_name', '')),
              normalized_status(e.get('status')), evidence='legacy_extraction')
        events[-1]['legacy_metadata'] = e.copy()
    return events


def write_output(out, events, source, skipped, old_events, scanned_files=1, review_messages=None):
    if out.exists():
        raise ValueError('输出目录已存在；请指定一个新的目录，避免覆盖文件。')
    out.mkdir(parents=True)
    payload = {'schema_version': '1.0', 'source_type': source,
               'coverage': {'unrecognized_records': skipped,
                            'limitations': ['仅包含所选文件中可识别的事件', '不包含消息正文、完整命令、代码或人的内心判断；包含旧工具的来源、链接和检索词',
                                            '时间顺序不代表因果，缺失事件不等于未发生',
                                            '旧工具状态是启发式判断' if source == 'legacy' else '工具结果状态仅记录显式错误，其余为未知']},
               'sessions': sorted(set(e['session'] for e in events)), 'events': events}
    encoded = json.dumps(payload, ensure_ascii=False, indent=2)
    (out / 'events.json').write_text(encoded + '\n', encoding='utf-8')
    (out / 'trace_events_redacted.json').write_text(json.dumps(old_events, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    try:
        summary = legacy_redactor.render_markdown(old_events, scanned_files, len({e['session_hash'] for e in old_events}))
    except KeyError:
        summary = '# 工具调用摘要\n\n既有输入缺少生成旧版统计所需的字段；原有事件已逐项保留在 JSON 中，不能补造缺失值。\n'
    (out / 'trace_summary.md').write_text(summary, encoding='utf-8')
    template = (ROOT / 'scripts' / 'timeline.html').read_text(encoding='utf-8')
    # Escape HTML-significant characters even though all fields are whitelisted.
    embedded = encoded.replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    (out / 'timeline.html').write_text(template.replace('__EVENTS_JSON__', embedded).replace('__REVIEW_MESSAGES__', '{}'), encoding='utf-8')
    if review_messages is not None:
        private_json = json.dumps(review_messages, ensure_ascii=False).replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
        private_page = template.replace('__EVENTS_JSON__', embedded).replace('__REVIEW_MESSAGES__', private_json)
        private_path = out / 'message-review-private.html'
        # Private by default; it contains unredacted local conversation text.
        with open(private_path, 'x', encoding='utf-8', opener=lambda p, flags: os.open(p, flags, 0o600)) as file:
            file.write(private_page)
        print('已生成含未脱敏对话的本机审阅页 message-review-private.html；请勿直接分享该文件。')
    print(f'已生成 {len(events)} 条事件，{len(payload["sessions"])} 个会话：{out}')
    if skipped:
        print(f'未识别或跳过 {skipped} 条记录；请核对覆盖情况。')
    print('分享前请参与者检查全部文件，包括检索词、链接、时间和手写备注。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    ls = sub.add_parser('list', help='列出旧版脱敏数据的会话')
    ls.add_argument('--input', required=True, type=Path)
    old = sub.add_parser('legacy', help='导出选中的旧版脱敏会话')
    old.add_argument('--input', required=True, type=Path)
    old.add_argument('--session', required=True, action='append')
    old.add_argument('--output', required=True, type=Path)
    raw = sub.add_parser('raw', help='在本机处理明确选择的原始会话')
    raw.add_argument('--input', required=True, type=Path)
    raw.add_argument('--format', required=True, choices=('codex', 'claude', 'opencode'))
    raw.add_argument('--domain-only', action='store_true', help='沿用旧工具选项，仅保留目标链接域名')
    raw.add_argument('--review-messages', action='store_true', help='额外生成包含原始对话正文的本机审阅页；需参与者明确选择')
    raw.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.mode == 'list':
        counts = Counter(str(e['session_hash']) for e in read_legacy(args.input))
        for sid, count in counts.most_common():
            # Reject unexpected content in IDs instead of printing it.
            if re.fullmatch(r'[a-fA-F0-9]{8}', sid):
                print(f'{sid}  {count} 条工具事件')
        return
    if args.mode == 'legacy':
        if any(not re.fullmatch(r'[a-fA-F0-9]{8}', s) for s in args.session) or len(set(args.session)) != len(args.session):
            raise ValueError('会话 ID 应为互不重复的 8 位十六进制值。')
        data = read_legacy(args.input)
        events = parse_legacy(data, args.session)
        old_events = [e for e in data if str(e['session_hash']) in args.session]
        write_output(args.output, events, 'legacy', 0, old_events)
    else:
        if args.format == 'opencode' and args.review_messages:
            raise ValueError('OpenCode 对话正文审阅尚未支持；可以继续提取工具事件。')
        parser_fn = {'codex': legacy_redactor.parse_codex_jsonl,
                     'claude': legacy_redactor.parse_claude_jsonl,
                     'opencode': legacy_redactor.parse_opencode_json}[args.format]
        _, old_events = parser_fn(args.input, domain_only=args.domain_only)
        legacy_redactor.compute_retries(old_events)
        if args.format == 'opencode':
            if not old_events:
                raise ValueError('没有识别到 OpenCode 工具事件。请检查文件格式。')
            events, skipped, messages = parse_legacy(old_events, [old_events[0]['session_hash']]), 0, {}
        else:
            events, skipped, messages = parse_raw(args.input, args.format, args.review_messages)
            calls = [e for e in events if e['event_type'] == 'tool_call']
            # Match only when both parsers found the same ordered tool calls.
            matches = len(calls) == len(old_events) and all(
                call['timestamp'] == (old.get('timestamp') or None)
                and call['tool_category'] == category(old.get('tool_name', ''))
                for call, old in zip(calls, old_events))
            if matches:
                for call, old in zip(calls, old_events):
                    call['legacy_metadata'] = old.copy()
            elif old_events:
                print('注意：两种解析器的工具调用未完全匹配；旧工具结果完整保存在独立 JSON，未猜测逐条关联。')
        write_output(args.output, events, args.format, skipped, old_events, review_messages=messages if args.review_messages else None)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f'无法导出：{exc}', file=sys.stderr)
        sys.exit(1)
