import http.client
import json
import threading
import unittest

from app import ROOT, server_for


class HttpTest(unittest.TestCase):
    def setUp(self):
        self.data = {'connected': True, 'members': []}
        self.search_terms = []
        self.server = server_for(0, lambda: self.data, watch=lambda: {'activity':{'state':'ready','at':100}}, names={'items':{'Test':'测试'}},
                                 room=lambda: {'connected':True, 'revision':1, 'membersRevision':1}, reload=lambda: dict(self.data, forced=True),
                                 search=self.search)
        self.t = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.t.start()
        self.port = self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.t.join()

    def request(self, method, path, headers=None, port=None):
        with_http = http.client.HTTPConnection('127.0.0.1', port or self.port, timeout=5)
        try:
            with_http.request(method, path, headers=headers or {})
            res = with_http.getresponse()
            self.response_headers = dict(res.getheaders())
            return res.status, res.read()
        finally:
            with_http.close()

    def search(self, query):
        self.search_terms.append(query)
        if query == '失败':
            raise RuntimeError('test-secret')
        if query == '查无此人':
            return {'error': '此人不在本地可查范围。'}
        return {'member': {'name': query}}

    def test_player_get_decodes_query_and_uses_existing_security_headers(self):
        path = '/api/player?q=%E6%B5%8B%E8%AF%95+%E7%8E%A9%E5%AE%B6%23CN6'
        headers = {'X-TFT-Desk': '1'}
        for rejected in ({}, dict(headers, Host='external.invalid'), dict(headers, Origin='https://external.invalid'),
                         dict(headers, **{'Sec-Fetch-Site': 'cross-site'})):
            self.assertEqual(self.request('GET', path, rejected)[0], 403)
        self.assertEqual(self.request('POST', path, headers)[0], 405)
        code, body = self.request('GET', path, headers)
        self.assertEqual((code, json.loads(body)), (200, {'member': {'name': '测试 玩家#CN6'}}))
        self.assertEqual(self.search_terms, ['测试 玩家#CN6'])
        for key in ('Cache-Control', 'X-Content-Type-Options', 'Cross-Origin-Resource-Policy', 'Content-Security-Policy', 'Referrer-Policy'):
            self.assertIn(key, self.response_headers)
        self.assertEqual(self.response_headers['Cache-Control'], 'no-store')

    def test_player_get_rejects_invalid_queries_and_sanitizes_exceptions(self):
        headers = {'X-TFT-Desk': '1'}
        for suffix in ('', '?q=', '?q=x&q=y', '?other=x', '?q=x%0A', '?q=%FF', '?q=x%23', '?q=x%2', '?q=' + 'a' * 101):
            with self.subTest(suffix=suffix):
                code, body = self.request('GET', '/api/player' + suffix, headers)
                self.assertEqual(code, 400)
                self.assertEqual(set(json.loads(body)), {'error'})
        self.assertEqual(self.search_terms, [])
        code, body = self.request('GET', '/api/player?q=%E5%A4%B1%E8%B4%A5', headers)
        self.assertEqual(code, 500)
        self.assertEqual(set(json.loads(body)), {'error'})
        self.assertNotIn(b'test-secret', body)
        code, body = self.request('GET', '/api/player?q=%E6%9F%A5%E6%97%A0%E6%AD%A4%E4%BA%BA', headers)
        self.assertEqual((code, json.loads(body)), (200, {'error': '此人不在本地可查范围。'}))

    def test_home_and_allowed_assets(self):
        self.assertIn('弈册'.encode(), self.request('GET', '/')[1])
        self.assertEqual(self.request('GET', '/app.js')[0], 200)
        self.assertEqual(self.request('GET', '/style.css')[0], 200)
        expected_portraits_status = 200 if (ROOT / 'web' / 'portraits.webp').is_file() else 404
        self.assertEqual(self.request('GET', '/portraits.webp')[0], expected_portraits_status)
        self.assertEqual(self.request('GET', '/tft_client.py')[0], 404)

    def test_history_icons_are_served_from_a_scoped_asset_root(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as directory:
            root = Path(directory)
            icon = root / 'units' / 'champion.png'
            icon.parent.mkdir()
            icon.write_bytes(b'png-fixture')
            server = server_for(0, lambda: {}, history_icon_root=root)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                code, body = self.request('GET', '/history-icons/units/champion.png', port=server.server_port)
                self.assertEqual((code, body), (200, b'png-fixture'))
                self.assertEqual(self.response_headers['Content-Type'], 'image/png')
                self.assertEqual(self.request('GET', '/history-icons/units/champion.png',
                                              {'Sec-Fetch-Site': 'cross-site'}, server.server_port)[0], 403)
                for path in ('/history-icons/../../app.py', '/history-icons/units/%2e%2e%2fapp.py',
                             '/history-icons/assets/catalog.zh.json', '/history-icons/units/not-found.png'):
                    with self.subTest(path=path):
                        self.assertEqual(self.request('GET', path, {'X-TFT-Desk':'1'}, server.server_port)[0], 404)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()

    def test_mini_is_served_without_exposing_game_controls(self):
        self.assertIn('弈册 - Mini'.encode(), self.request('GET', '/mini')[1])
        for route in ('/mini.css', '/mini.js'):
            self.assertEqual(self.request('GET', route)[0], 200)
        self.assertIn(b'id="mini-open"', self.request('GET','/')[1])
        h = {'X-TFT-Desk': '1'}
        self.assertEqual(self.request('GET', '/api/mini/window')[0], 403)
        self.assertEqual(json.loads(self.request('GET', '/api/mini/window', h)[1]),
                         {'native': False, 'pinned': False})
        for action in ('accept', 'matchmaking', 'open', 'pin'):
            self.assertEqual(self.request('POST', '/api/mini/window/' + action, h)[0], 405)

    def test_mini_window_routes_open_and_pin_only_the_mini_companion(self):
        class Window:
            pinned = False
            opened = None
            def open(self, url): self.opened = url
            def toggle_pin(self): self.pinned = not self.pinned; return self.pinned
        window = Window()
        server = server_for(0, lambda: {}, mini=window)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_port
            headers = {'X-TFT-Desk':'1'}
            self.assertEqual(json.loads(self.request('GET','/api/mini/window',headers,port)[1]),
                             {'native':True,'pinned':False})
            self.assertEqual(self.request('POST','/api/mini/window/open',dict(headers, Origin='https://external.invalid'),port)[0],403)
            self.assertIsNone(window.opened)
            self.assertEqual(self.request('POST','/api/mini/window/open',headers,port)[0],200)
            self.assertEqual(window.opened,f'http://127.0.0.1:{port}/mini')
            self.assertEqual(json.loads(self.request('POST','/api/mini/window/pin',headers,port)[1]),{'pinned':True})
            self.assertTrue(window.pinned)
            self.assertEqual(self.request('POST','/api/mini/window/accept',headers,port)[0],405)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_api_will_not_serve_cross_origin_or_write(self):
        self.assertEqual(self.request('GET', '/api/snapshot', {'Host':'external.invalid'})[0],403)
        self.assertEqual(self.request('GET', '/api/snapshot', {'Origin':'https://external.invalid'})[0],403)
        self.assertEqual(self.request('GET', '/api/snapshot', {'Sec-Fetch-Site':'cross-site'})[0],403)
        self.assertEqual(self.request('GET', '/api/snapshot')[0],403)
        self.assertEqual(self.request('POST', '/api/snapshot')[0],405)
        code, body = self.request('GET','/api/snapshot',{'X-TFT-Desk':'1'})
        self.assertEqual((code,json.loads(body)),(200,self.data))

    def test_activity_and_catalog_are_independent_and_read_only(self):
        for path in ('/api/activity','/api/catalog'):
            self.assertEqual(self.request('GET',path)[0],403)
            self.assertEqual(self.request('POST',path)[0],405)
        h={'X-TFT-Desk':'1'}
        self.assertEqual(json.loads(self.request('GET','/api/activity',h)[1])['activity']['state'],'ready')
        self.assertEqual(json.loads(self.request('GET','/api/catalog',h)[1])['items'],[['Test','测试']])

    def test_room_revision_is_read_only_and_manual_refresh_has_its_own_loader(self):
        h = {'X-TFT-Desk':'1'}
        for path in ('/api/room', '/api/snapshot?refresh=1'):
            self.assertEqual(self.request('GET',path)[0],403)
            self.assertEqual(self.request('POST',path,h)[0],405)
        self.assertEqual(json.loads(self.request('GET','/api/room',h)[1]),
                         {'connected':True, 'revision':1, 'membersRevision':1})
        self.assertTrue(json.loads(self.request('GET','/api/snapshot?refresh=1',h)[1])['forced'])
