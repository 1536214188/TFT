import http.client
import json
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import app


DECK = {'id':'sample', 'name':{'zh_CN':'样例阵容'}, 'teamCode':'abcTFTSet19',
        'units':[{'key':'DA_Hero19','items':['DA_Thing',None], 'cell':{'x':7,'y':4},'tier':2},
                 {'key':'DA_Other19','cell':None}],
        'traits':[{'key':'DA_Trait19','numUnits':2,'style':1}],
        'stat':{'opTier':'S','deck':{'avgPlacement':3.05,'top4Rate':.72,'winRate':.16,'pickRate':.04}},
        'early':{'level':'5','units':[{'characterId':'DA_Hero19','cell':{'x':9,'y':1}}]}}
NAMES = {'units':{'DA_Hero19':'样例弈子'},'items':{'DA_Thing':'样例装备'},'traits':{'DA_Trait19':'样例羁绊'}}


class OpggTest(unittest.TestCase):
    def test_board_uses_only_actual_valid_cells(self):
        from opgg import decks
        result = decks({'data':[DECK], 'metadata':{'gameStatDateTime':'2026-12-10T12:28:42.000Z'}}, NAMES)
        [row] = result['rows']
        self.assertEqual(row['set'], 19)
        self.assertEqual(row['units'][0]['name'], '样例弈子')
        self.assertEqual(row['units'][0]['items'], ['样例装备'])
        self.assertEqual(row['units'][0]['cell'], [7, 4])
        self.assertEqual(row['units'][1]['name'], 'DA_Other19')
        self.assertIsNone(row['units'][1]['cell'])
        self.assertIsNone(row['early']['units'][0]['cell'])
        self.assertEqual(row['early']['level'], 5)
        self.assertEqual(row['traits'][0]['name'], '样例羁绊')
        self.assertEqual(row['stats']['top4Rate'], .72)

    def test_augments_reorder_using_headers_and_drop_markup(self):
        from opgg import augments
        result = augments({'headers':['imageUrl','tier','name','desc','apiName'],
                           'rows':[['https://example.invalid/a.png','gold','示例','甲<br><b>乙</b>','DA_A']]})
        self.assertEqual(result['rows'], [{'id':'DA_A','tier':'gold','name':'示例','desc':'甲\n乙'}])

    def test_mcp_sends_fixed_public_calls_and_closes_session(self):
        from opgg import MCP_URL, call_tool
        from io import BytesIO
        from email.message import Message
        calls = []
        class Response(BytesIO):
            def __init__(self, status, payload=None, event=False):
                body = json.dumps(payload).encode() if payload is not None else b''
                super().__init__((b': heartbeat\n\nevent: message\ndata: '+body+b'\n\n') if event else body)
                self.status = status
                self.headers = Message()
                self.headers['Content-Type'] = 'text/event-stream' if event else 'application/json'
                if payload and payload.get('id') == 1:
                    self.headers['Mcp-Session-Id'] = 'test-session'
        def request(req, timeout):
            calls.append((req.full_url, req.get_method(), json.loads(req.data) if req.data else None, req.get_header('Mcp-session-id')))
            responses = {1:lambda:Response(200, {'jsonrpc':'2.0','id':1,'result':{'protocolVersion':'2025-06-18'}}),
                         2:lambda:Response(202),3:lambda:Response(200,{'jsonrpc':'2.0','id':2,'result':{'content':[{'type':'text','text':'{"data":[]}' }]}}, event=True),
                         4:lambda:Response(204)}
            return responses[len(calls)]()
        self.assertEqual(call_tool('decks', opening=request), {'data':[]})
        self.assertEqual([x[0] for x in calls], [MCP_URL]*4)
        self.assertEqual(calls[1][2]['method'], 'notifications/initialized')
        self.assertEqual(calls[2][2]['params'], {'name':'tft_list_meta_decks','arguments':{}})
        self.assertEqual(calls[2][3], 'test-session')
        self.assertEqual(calls[3][1], 'DELETE')
        with self.assertRaises(KeyError):
            call_tool('player', opening=request)
        self.assertEqual(len(calls), 4)

    def test_public_cache_keeps_last_success_but_retries_later(self):
        from opgg import PublicMeta
        from unittest.mock import Mock
        upstream = Mock(side_effect=[{'data':[DECK]},TimeoutError('private diagnostic'),{'data':[DECK]}])
        feed = PublicMeta(NAMES, upstream)
        with patch('opgg.monotonic', return_value=1):
            self.assertFalse(feed.get('decks')['stale'])
            self.assertFalse(feed.get('decks')['stale'])
        self.assertEqual(upstream.call_count, 1)
        with patch('opgg.monotonic', return_value=400):
            self.assertTrue(feed.get('decks')['stale'])
            self.assertTrue(feed.get('decks')['stale'])
        self.assertEqual(upstream.call_count, 2)
        with patch('opgg.monotonic', return_value=500):
            self.assertFalse(feed.get('decks')['stale'])

    def test_opgg_http_uses_protected_fixed_routes(self):
        calls = []
        def get(kind):
            calls.append(kind)
            if kind=='augments':
                raise TimeoutError('private diagnostic')
            return {'rows':[],'stale':False}
        with app.server_for(0, lambda:{}, opgg=get) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True)
            t.start()
            def request(path, headers=None, method='GET'):
                conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                try:
                    conn.request(method,path,headers=headers or {})
                    r=conn.getresponse()
                    return r.status,r.read()
                finally:
                    conn.close()
            try:
                h={'X-TFT-Desk':'1'}
                self.assertEqual(request('/opgg')[0],200)
                self.assertIn(b'id="opgg-open"',request('/')[1])
                self.assertEqual(request('/opgg.js')[0],200)
                self.assertEqual(request('/api/opgg/decks')[0],403)
                self.assertEqual(request('/api/opgg/decks',dict(h,Origin='https://example.invalid'))[0],403)
                self.assertEqual(request('/api/opgg/decks?q=RiotID',h)[0],404)
                self.assertEqual(request('/api/opgg/player',h)[0],404)
                self.assertEqual(request('/api/opgg/decks',h,'POST')[0],405)
                self.assertEqual(calls, [])
                self.assertEqual(request('/api/opgg/decks',h)[0],200)
                code,body=request('/api/opgg/augments',h)
                self.assertEqual(code,503)
                self.assertNotIn(b'private diagnostic',body)
                self.assertEqual(calls,['decks','augments'])
            finally:
                server.shutdown()
                t.join()
