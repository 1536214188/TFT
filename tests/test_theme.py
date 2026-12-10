import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from app import server_for


class ThemeTest(unittest.TestCase):
    def test_palette_setting_survives_server_restart_and_rejects_other_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'appearance.json'

            def exercise(actions):
                with server_for(0, lambda: {}, appearance_path=target) as server:
                    worker = threading.Thread(target=server.serve_forever, daemon=True)
                    worker.start()
                    conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
                    trusted = {'X-TFT-Desk': '1', 'Content-Type': 'application/json'}
                    try:
                        for method, path, headers, body, expected, theme in actions:
                            conn.request(method, path, body=body, headers={**trusted, **headers})
                            response = conn.getresponse()
                            content = response.read()
                            self.assertEqual(response.status, expected)
                            if theme is not None:
                                self.assertEqual(json.loads(content), {'theme': theme})
                    finally:
                        conn.close()
                        server.shutdown()
                        worker.join()

            route = '/api/appearance'
            exercise([
                ('GET', route, {}, None, 200, 'light'),
                ('PUT', route, {'Origin': 'https://other.example'}, '{"theme":"dark"}', 403, None),
                ('PUT', route, {'X-TFT-Desk': ''}, '{"theme":"dark"}', 403, None),
                ('PUT', route, {}, '{"theme":"unlisted"}', 400, None),
                ('PUT', route, {}, '{"theme":"aurora","extra":true}', 400, None),
                ('PUT', '/api/snapshot', {}, '{"theme":"dark"}', 405, None),
                ('PUT', route, {}, '{"theme":"aurora"}', 200, 'aurora'),
            ])
            self.assertEqual(json.loads(target.read_text()), {'theme': 'aurora'})
            exercise([('GET', route, {}, None, 200, 'aurora')])

    def test_palette_assets_are_reachable(self):
        with server_for(0, lambda: {}) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            conn = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)
            try:
                for file, marker in [('/', 'id="theme-menu"'), ('/theme.js', 'BUILTIN_DARK_THEME_IDS'),
                                     ('/theme-presets.css', "data-theme-id='aurora'")]:
                    conn.request('GET', file)
                    result = conn.getresponse()
                    value = result.read()
                    self.assertEqual(result.status, 200)
                    self.assertIn(marker.encode(), value)
            finally:
                conn.close()
                server.shutdown()
                worker.join()