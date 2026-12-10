import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_model import SELF, PARTY, party_line, game
from tft_client import collect, Connection, ClientError, discover, history_path, read_log, LiveDesk


class FakeLCU:
    def __init__(self, refs=True):
        self.calls = []
        self.refs = refs
        self.overrides = {}

    def get(self, path):
        self.calls.append(path)
        if path in self.overrides:
            return self.overrides[path]
        if path == '/lol-summoner/v1/current-summoner':
            return {'puuid': SELF, 'gameName': '测试账号', 'tagLine': 'CN6', 'summonerLevel': 78, 'summonerId': 598293034762}
        if path == '/lol-lobby/v1/parties/player':
            if not self.refs:
                raise ClientError('party unavailable')
            return {'parties': [{'partyId': PARTY, 'puuid': SELF}]}
        if path == history_path(SELF):
            return {'games': [game('m1',1700000000000,3)]}
        raise ClientError('HTTP 404')


class ClientTest(unittest.TestCase):
    def test_exact_riot_id_for_roster_returns_same_member_as_snapshot(self):
        local = FakeLCU()
        desk = LiveDesk(Path('not-a-real-fixture.log'), {})
        with patch('tft_client.discover', return_value=local):
            self.assertEqual(desk.search('测试账号#cn6'), {'member': desk.snapshot()['members'][0]})
            self.assertEqual(set(desk.search('测试账号#CN5')), {'error'})
            self.assertEqual(set(desk.search('测试账')), {'error'})
            self.assertEqual(set(desk.search(SELF)), {'error'})
        self.assertEqual(local.calls.count(history_path(SELF)), 1)

    def test_history_search_reuses_only_validated_participant_identities(self):
        local = FakeLCU()
        earlier = game('m1', 1700000000000, 3)
        rival = earlier['json']['participants'][0]
        rival.update(puuid='history-player', riotIdGameName='曾对局玩家', riotIdTagline='CN6')
        unrelated = game('not-owned', 1700000001000, 2, identity='not-ours')
        unrelated['json']['participants'][0].update(riotIdGameName='不在本人对局的玩家')
        earlier['json']['participants'].append(
            {'puuid': '../invalid', 'placement': 4, 'riotIdGameName': '无效索引'})
        local.overrides[history_path(SELF)] = {'games': [earlier, unrelated]}
        local.overrides[history_path('history-player')] = {'games': [earlier]}
        local.overrides['/lol-summoner/v2/summoners/puuid/history-player'] = {
            'puuid': 'history-player', 'gameName': '曾对局玩家', 'tagLine': 'CN6', 'summonerLevel': 42,
            'summonerId': 598293034762}
        desk = LiveDesk(Path('not-a-real-fixture.log'), {})
        with patch('tft_client.discover', return_value=local):
            exact = desk.search('曾对局玩家#CN6')
            self.assertEqual(desk.search('曾对局玩家'), exact)
            seen_calls = list(local.calls)
            self.assertEqual(set(desk.search('不在本人对局的玩家')), {'error'})
            self.assertEqual(set(desk.search('无效索引')), {'error'})
        self.assertEqual(local.calls, seen_calls)
        member = exact['member']
        self.assertEqual(member['profile'], {'tag': 'CN6', 'level': 42})
        self.assertEqual(member['history'][0]['placement'], 1)
        self.assertEqual(set(member), {'name', 'isSelf', 'profile', 'role', 'error', 'history', 'summary', 'summaryQueue'})
        for value in ('history-player', SELF, 'not-owned', '598293034762'):
            self.assertNotIn(value, json.dumps(exact))

    def test_ambiguous_history_name_requires_exact_tag(self):
        local = FakeLCU()
        recent = game('m1', 1700000000000, 3)
        recent['json']['participants'].extend({'puuid': pid, 'placement': place, 'riotIdGameName': '重名棋手',
                                                'riotIdTagline': tag} for pid, tag, place in
                                               [('same-first', 'CN6', 4), ('same-second', 'CN4', 5)])
        local.overrides[history_path(SELF)] = {'games': [recent]}
        local.overrides[history_path('same-second')] = {'games': [recent]}
        desk = LiveDesk(Path('not-a-real-fixture.log'), {})
        with patch('tft_client.discover', return_value=local):
            self.assertIn('重名', desk.search('重名棋手')['error'])
            self.assertNotIn(history_path('same-first'), local.calls)
            self.assertNotIn(history_path('same-second'), local.calls)
            self.assertEqual(desk.search('重名棋手#CN4')['member']['history'][0]['placement'], 5)

    def test_history_lookup_reports_unavailable_instead_of_substituting_other_player(self):
        local = FakeLCU()
        desk = LiveDesk(Path('not-a-real-fixture.log'), {})
        local.overrides[history_path('another')] = {'games': [game('wrong', 1, 2)]}
        local.overrides[history_path('another')]['games'][0]['json']['participants'][0]['puuid'] = 'mismatch'
        with patch('tft_client.discover', return_value=local):
            self.assertEqual(set(desk.search('非查询玩家')), {'error'})
            self.assertIn(history_path('another'), local.calls)
        with patch('tft_client.discover', side_effect=ClientError('未发现客户端')):
            disconnected = LiveDesk(Path('not-a-real-fixture.log'), {})
            self.assertEqual(disconnected.search('非查询玩家'), {'error': '未发现客户端'})

    def test_member_header_uses_real_public_profile_fields(self):
        data = collect(FakeLCU(), Path('not-a-real-fixture.log'))
        self.assertEqual(data['members'][0].get('profile'), {'tag': 'CN6', 'level': 78})
        self.assertNotIn('598293034762', json.dumps(data))

    def test_room_tracks_exit_and_queue_change_without_fetching_history(self):
        import tft_client
        local = FakeLCU()
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'TFT.log'
            with patch('tft_client.discover', return_value=local):
                desk=tft_client.LiveDesk(p, {}, room_ttl=0)
                p.write_text('\n'.join(['Selecting GameMode[匹配] with QueueId[1090]', party_line([{'puuid':SELF}]), 'Entering LobbyState[ETFTLobbyState::SocialMode]', '']), encoding='utf-8')
                a=desk.room()
                desk.snapshot()
                with p.open('a', encoding='utf-8') as f:
                    f.write('Entering LobbyState[ETFTLobbyState::Frontend]\n')
                b=desk.room()
                with p.open('a', encoding='utf-8') as f:
                    f.write('Selecting GameMode[排位] with QueueId[1100]\n'+party_line([{'puuid':SELF}])+'\nEntering LobbyState[ETFTLobbyState::SocialMode]\n')
                c=desk.room()
                desk.snapshot()
        self.assertEqual([s['party']['queue'] for s in (a,b,c)],[1090,0,1100])
        self.assertEqual([s['party']['quality'] for s in (a,b,c)],['snapshot','no_party','snapshot'])
        self.assertEqual(len({s['revision'] for s in (a,b,c)}),3)
        self.assertEqual(local.calls.count(history_path(SELF)),1)

    def test_discover_uses_readable_standalone_client_without_wmi(self):
        with patch('tft_client.sys.platform', 'win32'), patch('subprocess.CREATE_NO_WINDOW', 0, create=True), patch('subprocess.run', side_effect=FileNotFoundError), patch('tft_client.read_client_commands', create=True, return_value=iter([
            None, 'TFTTencentClient.exe LeagueClientPort=65536 LeagueClientAuthToken=no',
            'TFTTencentClient.exe LeagueClientPort="49152" LeagueClientAuthToken="sample-token_1"',
        ])):
            conn = discover()
        self.assertEqual(conn.port, 49152)

    def test_detected_client_without_arguments_has_distinct_error(self):
        with patch('tft_client.sys.platform', 'win32'), patch('subprocess.CREATE_NO_WINDOW', 0, create=True), patch('subprocess.run', side_effect=FileNotFoundError), patch('tft_client.read_client_commands', create=True, return_value=iter([None])):
            with self.assertRaisesRegex(ClientError, '检测到云顶.*无法读取'):
                discover()

    def test_match_lookup_is_no_query_and_scoped_to_listed_members(self):
        with TemporaryDirectory() as temp:
            p = Path(temp)/'TFT.log'
            p.write_text('\n'.join(['Selecting GameMode[棱彩音乐盛典 匹配] with QueueId[1090]',
                party_line([{'puuid': SELF,'role':'LEADER'}, {'puuid':'friend-test','role':'MEMBER'}]),
                'Entering LobbyState[ETFTLobbyState::SocialMode]', '']), encoding='utf-8')
            local = FakeLCU()
            data = collect(local, p)
        self.assertEqual((data['connected'], data['party']['quality'], data['party']['count']), (True, 'snapshot', 2))
        self.assertEqual(data['members'][0]['history'][0]['placement'], 3)
        self.assertEqual(data['members'][1]['error'], 'HTTP 404')
        self.assertIn('/lol-match-history/v1/products/tft/friend-test/matches', local.calls)
        self.assertTrue(all('?' not in c for c in local.calls))
        for secret in (SELF, 'friend-test', PARTY, 'secret-fixture'):
            self.assertNotIn(secret, json.dumps(data))

    def test_account_history_survives_absent_roster(self):
        data = collect(FakeLCU(False), Path('not-a-real-fixture.log'))
        self.assertTrue(data['connected'])
        self.assertIsNone(data['party']['count'])
        self.assertEqual(data['members'][0]['summary']['count'],1)

    def test_invalid_paths_are_refused_before_network(self):
        for path in ('/lol-lobby/v2/lobby/matchmaking/search','https://example.com', '/lol-match-history/v1/products/tft/self/matches?beginIndex=0'):
            with self.assertRaises(ValueError):
                Connection(29999,'test-token').get(path)
        with self.assertRaises(ValueError):
            history_path('../other')

    def test_read_log_only_uses_complete_tail_lines(self):
        with TemporaryDirectory() as temp:
            p = Path(temp)/'TFT.log'
            p.write_bytes(b'a'*30+b'\nhello\nworld\npartial')
            self.assertEqual(read_log(p, cap=26), ['hello','world'])
