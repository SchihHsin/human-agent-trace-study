import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'scripts' / 'trace_study.py'


class ExportTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(CLI), *map(str, args)], capture_output=True, text=True)

    def test_raw_formats_do_not_export_content(self):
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
                for filename in ('events.json', 'timeline.html'):
                    content = (out / filename).read_text()
                    self.assertNotIn('synthetic private', content)
                    self.assertNotIn('call-one', content)
                    self.assertNotIn('tool-one', content)
                self.assertNotEqual(self.run_cli('raw', '--format', fmt, '--input', ROOT / 'examples' / f'{fmt}-synthetic.jsonl', '--output', out).returncode, 0)

    def test_legacy_selects_sessions_and_does_not_copy_sensitive_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'legacy.json'
            source.write_text(json.dumps([
                {'session_hash': '1234abcd', 'timestamp': '2026-01-01T00:00:00Z', 'tool_name': 'Bash', 'status': 'success', 'search_query': 'private words', 'target_domain': 'private.example'},
                {'session_hash': '4321abcd', 'tool_name': 'WebFetch', 'status': 'error'},
            ]))
            result = self.run_cli('legacy', '--input', source, '--session', '1234abcd', '--output', root / 'export')
            self.assertEqual(result.returncode, 0, result.stderr)
            text = (root / 'export' / 'events.json').read_text()
            self.assertNotIn('private', text)
            self.assertNotIn('1234abcd', text)
            data = json.loads(text)
            self.assertEqual(len(data['events']), 1)
            self.assertEqual(data['events'][0]['evidence'], 'legacy_extraction')
            self.assertEqual(data['events'][0]['event_type'], 'tool_event')
            self.assertEqual(data['events'][0]['status'], 'success')
            self.assertIsNone(data['events'][0]['related_event'])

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
