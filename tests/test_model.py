import json
import unittest
from datetime import datetime, timezone

import tft_model as model

SELF = 'self-test'
PARTY = 'fixture-party'


def game(gid, when, placement, queue=1090, *, identity=SELF):
    return {'metadata': {'match_id': gid}, 'json': {'game_datetime': when,
        'queue_id': queue, 'game_length': 2000, 'participants': [
            {'puuid': 'another', 'placement': 1, 'riotIdGameName': '非查询玩家'},
            {'puuid': identity, 'placement': placement, 'riotIdGameName': '测试玩家',
             'level': 8, 'units': [{'character_id': 'TFT17_Foo', 'tier': 2, 'itemNames': ['TFT_Item_A']}],
             'traits': [{'name': 'TFT17_FooTrait', 'tier_current': 2}]}]}}


def party_line(players, party=PARTY):
    body = {'player': {'currentParty': {'product': 'tft', 'partyId': party,
                                        'players': players, 'playerTokens': ['secret-fixture']}}}
    return '[2026.12.10-08.21.05:873] Log: ' + json.dumps(body)


class ModelTest(unittest.TestCase):
    def test_history_requires_exact_player_and_deduplicates(self):
        a = game('m1', 1700000000000, 2)
        b = game('m2', 1710000000000, 4, 1100)
        b['json'] = json.dumps(b['json'])
        result = model.parse_history({'active_puuid': 'not-self', 'games': [a, a, b, game('m3', 1, 5, identity='third')]}, SELF)
        self.assertEqual([g['placement'] for g in result], [4, 2])
        self.assertEqual(result[1]['participants'][1]['units'][0]['tier'], 2)
        self.assertNotIn(SELF, json.dumps(result))
        self.assertNotIn('m1', json.dumps(result))
        self.assertEqual(model.summary(result), {'count': 2, 'average': 3.0, 'top4': 2, 'wins': 0})
        self.assertEqual(model.summary(result, 1090)['count'], 1)

    def test_portrait_catalog_is_carried_as_a_slot_number(self):
        result = model.parse_history({'games':[game('m4',1700000000000,2)]}, SELF,
                                     {'units':{'TFT17_Foo':'示例棋子'},'traits':{},'items':{},
                                      'portraits':{'TFT17_Foo':27}})
        self.assertEqual(result[0]['participants'][1]['units'][0]['portrait'],27)
        self.assertEqual(result[0]['participants'][1]['units'][0]['name'],'示例棋子')

    def test_participant_augments_use_only_structured_lists_and_item_catalog(self):
        missing = game('missing', 1, 2)
        empty = game('empty', 2, 2)
        selected = game('selected', 3, 2)
        empty['json']['participants'][1]['augments'] = []
        selected['json']['participants'][0]['augments'] = ['TFT17_Augment_Known', 'TFT17_Augment_Unknown',
                                                           {'name': 'not-an-id'}, '<invalid>', 'bad\nkey']
        selected['json']['participants'][1]['augments'] = [None, 42, '']
        selected['json']['participants'][1]['augmentNames'] = ['not-the-canonical-field']
        catalog = {'items': {'TFT17_Augment_Known': '示例强化'}, 'traits': {'TFT17_FooTrait': '不是强化'}}
        boards = [g['participants'] for g in model.parse_history({'games': [missing, empty, selected]}, SELF, catalog)]
        self.assertEqual([[p['augments'] for p in board] for board in boards],
                         [[['示例强化', 'TFT17_Augment_Unknown'], None], [None, []], [None, None]])

    def test_player_query_accepts_name_or_riot_id_without_guessing_partial_tags(self):
        self.assertEqual(model.player_query(' 测试棋手 '), ('测试棋手', ''))
        self.assertEqual(model.player_query('测试棋手#CN6'), ('测试棋手', 'CN6'))
        for query in ('', '测试棋手#', '测试棋手##CN6', '测试棋手#CN#6', 'x' * 101,
                      '棋手#' + 'x' * 17, ' bad\nname ', None):
            with self.subTest(query=query):
                self.assertIsNone(model.player_query(query))

    def test_empty_summary_no_fabricated_metrics(self):
        self.assertEqual(model.summary([])['average'], None)

    def test_confirmed_roster_uses_log_not_wrong_current_party(self):
        players = [{'puuid': SELF, 'role': 'LEADER'}, {'puuid': 'friend', 'role': 'MEMBER'}]
        log = model.parse_log(['Selecting GameMode[棱彩音乐盛典 匹配] with QueueId[1090]',
                               'Setting ActiveQueueId=[1090]', party_line(players),
                               'Entering LobbyState[ETFTLobbyState::SocialMode]'])
        refs = {'currentParty': {'partyId': 'wrong', 'players': [{'puuid': 'wrong'}]},
                'parties': [{'partyId': PARTY, 'puuid': SELF}]}
        members, quality = model.confirmed_roster(log, refs, SELF)
        self.assertEqual([m['puuid'] for m in members], [SELF, 'friend'])
        self.assertEqual((log['queue'], log['mode'], log['phase'], quality), (1090, '棱彩音乐盛典 匹配', 'SocialMode', 'snapshot'))
        self.assertEqual(log['at'], int(datetime(2026,12,10,8,21,5,873000,tzinfo=timezone.utc).timestamp()*1000))
        self.assertNotIn('secret-fixture', repr(log))

    def test_cleared_or_mismatched_roster_is_not_shown(self):
        line = party_line([{'puuid': SELF, 'role': 'LEADER'}])
        social = 'Entering LobbyState[ETFTLobbyState::SocialMode]'
        refs = {'parties': [{'partyId': PARTY, 'puuid': SELF}]}
        self.assertEqual(model.confirmed_roster(model.parse_log([line, social, 'Entering LobbyState[ETFTLobbyState::SoloMode]']), refs, SELF), ([], 'no_party'))
        self.assertEqual(model.confirmed_roster(model.parse_log([line, social]), {'parties':[{'partyId':'wrong'}]}, SELF), ([], 'unconfirmed'))
        self.assertEqual(model.confirmed_roster(model.parse_log([line, social, 'Log: {"player":{"currentParty":null}}']), refs, SELF), ([], 'unconfirmed'))

    def test_active_queue_change_does_not_reuse_other_queue_label(self):
        log = model.parse_log(['Selecting GameMode[旧模式] with QueueId[1090]', 'Setting ActiveQueueId=[1100]'])
        self.assertEqual((log['queue'], log['mode']), (1100, '排位'))
