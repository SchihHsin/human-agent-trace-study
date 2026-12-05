import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'scripts' / 'trace_study.py'


class ExportTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), *map(str, args)], capture_output=True, text=True)

    def test_raw_formats_export_messages_without_tool_arguments(self):
        for fmt in ('codex', 'claude'):
            with self.subTest(fmt=fmt), tempfile.TemporaryDirectory() as temp:
                out = Path(temp) / 'export'
                result = self.run_cli('raw', '--format', fmt, '--input', ROOT / 'examples' / f'{fmt}-synthetic.jsonl', '--output', out)
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads((out / 'events.json').read_text())
                kinds = [e['event_type'] for e in data['events']]
                self.assertIn('user_message', kinds)
                self.assertIn('assistant_message', kinds)
                self.assertIn('tool_call', kinds)
                self.assertIn('tool_result', kinds)
                call = next(e for e in data['events'] if e['event_type'] == 'tool_call')
                result_event = next(e for e in data['events'] if e['event_type'] == 'tool_result')
                self.assertEqual(result_event['related_event'], call['id'])
                self.assertIn('legacy_metadata', call)
                old = json.loads((out / 'trace_events_redacted.json').read_text())
                self.assertEqual(call['legacy_metadata'], old[0])
                self.assertTrue((out / 'trace_summary.md').is_file())
                with zipfile.ZipFile(out / 'collaboration-trace.zip') as archive:
                    self.assertIsNone(archive.testzip())
                    self.assertEqual(set(archive.namelist()), {'events.json', 'timeline.html', 'trace_events_redacted.json', 'trace_summary.md'})
                    for member in archive.namelist():
                        self.assertEqual(archive.read(member), (out / member).read_bytes())
                messages = [e['message_text'] for e in data['events'] if 'message_text' in e]
                self.assertTrue(any(('示例：' in m or 'synthetic private' in m) for m in messages))
                for filename in ('events.json', 'timeline.html'):
                    content = (out / filename).read_text()
                    self.assertNotIn('synthetic private command', content)
                    self.assertNotIn('synthetic private output', content)
                    self.assertNotIn('call-one', content)
                    self.assertNotIn('tool-one', content)
                self.assertNotEqual(self.run_cli('raw', '--format', fmt, '--input', ROOT / 'examples' / f'{fmt}-synthetic.jsonl', '--output', out).returncode, 0)

    def test_legacy_selects_sessions_without_dropping_original_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'legacy.json'
            source.write_text(json.dumps([
                {'session_hash': '1234abcd', 'timestamp': '2026-01-01T00:00:00Z', 'tool_name': 'Bash', 'status': 'success', 'search_query': 'sample query', 'target_domain': 'example.org', 'duration_ms': 123, 'retry_seq': 2, 'future_field': 'preserve me'},
                {'session_hash': '4321abcd', 'tool_name': 'WebFetch', 'status': 'error'},
            ]))
            result = self.run_cli('legacy', '--input', source, '--session', '1234abcd', '--output', root / 'export')
            self.assertEqual(result.returncode, 0, result.stderr)
            text = (root / 'export' / 'events.json').read_text()
            data = json.loads(text)
            self.assertEqual(len(data['events']), 1)
            self.assertEqual(data['events'][0]['evidence'], 'legacy_extraction')
            self.assertEqual(data['events'][0]['event_type'], 'tool_event')
            self.assertEqual(data['events'][0]['status'], 'success')
            self.assertIsNone(data['events'][0]['related_event'])
            self.assertEqual(data['events'][0]['legacy_metadata'], json.loads(source.read_text())[0])
            self.assertEqual(json.loads((root / 'export' / 'trace_events_redacted.json').read_text()), [json.loads(source.read_text())[0]])
            with zipfile.ZipFile(root / 'export' / 'collaboration-trace.zip') as archive:
                self.assertEqual(json.loads(archive.read('trace_events_redacted.json')), [json.loads(source.read_text())[0]])

    def test_synthetic_search_keeps_old_source_and_query_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'input.jsonl'
            source.write_text('\n'.join(json.dumps(x) for x in [
                {'type':'response_item','timestamp':'2026-01-01T00:00:00Z','payload':{'type':'function_call','name':'WebSearch','call_id':'x','arguments':json.dumps({'query':'CANN tiling example'})}},
                {'type':'response_item','timestamp':'2026-01-01T00:00:01Z','payload':{'type':'function_call_output','call_id':'x','output':'https://example.org/guide'}},
            ]))
            result = self.run_cli('raw', '--input', source, '--format', 'codex', '--output', root / 'export')
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads((root / 'export' / 'events.json').read_text())
            details = data['events'][0]['legacy_metadata']
            self.assertEqual(details['search_query'], 'CANN tiling example')
            self.assertIn('example.org', details['result_domains'])
            self.assertEqual(details['duration_ms'], 1000)

    def test_message_content_is_escaped_in_html(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'in.jsonl'
            source.write_text(json.dumps({'type':'response_item', 'payload':{'type':'message', 'role':'user', 'content':[{'type':'input_text','text':'</script><script>alert(1)</script>'}]}}))
            result = self.run_cli('raw', '--format', 'codex', '--input', source, '--output', root / 'out')
            self.assertEqual(result.returncode, 0, result.stderr)
            content = (root / 'out' / 'timeline.html').read_text()
            self.assertNotIn('</script><script>alert(1)</script>', content)
            self.assertIn('\\u003c/script\\u003e', content)

    def test_opencode_single_tool_event_preserves_original_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'tool.json'
            source.write_text(json.dumps({'type': 'tool', 'sessionID': 'synthetic-session', 'tool': 'webfetch',
                                          'state': {'status': 'completed', 'input': {'url': 'https://example.org/docs'},
                                                    'output': 'Public sample response', 'time': {'start': 1700000000000, 'end': 1700000001000}}}))
            result = self.run_cli('raw', '--input', source, '--format', 'opencode', '--output', root / 'export')
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads((root / 'export' / 'events.json').read_text())
            self.assertEqual(data['events'][0]['legacy_metadata']['target_domain'], 'example.org')
            self.assertEqual(data['events'][0]['legacy_metadata']['duration_ms'], 1000)
            self.assertEqual(data['events'][0]['legacy_metadata']['tool_source'], 'opencode')

    def test_invalid_format_cannot_create_export(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'input.jsonl'
            source.write_text('{malformed}')
            result = self.run_cli('raw', '--input', source, '--format', 'codex', '--output', root / 'output')
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / 'output').exists())


if __name__ == '__main__':
    unittest.main()
