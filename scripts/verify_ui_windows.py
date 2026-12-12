"""Exercise the real web UI with an explicitly synthetic fixture (no account required)."""
import sys
import threading
from time import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import catalog, server_for
from tft_model import output_player, summary
from browser_smoke_windows import smoke


def sample():
    info = catalog()
    by_slot = {}
    for key, slot in info['portraits'].items():
        name = info['units'].get(key)
        if name and key.startswith('TFT17_'):
            by_slot.setdefault(slot, name)
    assert len(by_slot) >= 20, len(by_slot)
    choices = sorted(by_slot.items())
    games = []
    for i, own in enumerate((3, 7, 1, 5, 4, 2, 8, 1, 5, 6, 3, 2, 7, 1, 4, 2, 7, 4, 3, 6)):
        players = []
        for place in range(1,9):
            units = []
            for j in range(8):
                slot, name = choices[(i*11+place*7+j*3)%len(choices)]
                units.append({'name':name, 'portrait':slot, 'tier':1+j%3, 'items':['无尽之刃','正义之手'] if j in (0,4) else []})
            players.append({'name':f'样例棋手 {place}', 'queried':place==own, 'placement':place, 'level':8,
                            'units':units, 'traits':[{'name':'示例羁绊','size':4,'tier':2}],
                            'augments':['神赐锻炉'] if place==own else ([] if place==1 else None)})
        queue = 1090 if i%3==2 else 1100
        games.append({'queue':queue, 'mode':'匹配' if queue==1090 else '排位', 'at':1788147600000-i*32100000,
                      'duration':1977-i*17, 'placement':own, 'set':17, 'participants':players})
    if 'history18' in info:
        for match in games[:2]:
            match['set'] = 18
            player = match['participants'][match['placement']-1]
            row = {'units': [{'character_id':'DA_18_Varus','tier':2,'itemNames':[
                'DA_18_EmblemDefender','DA_HandOfJustice','DA_InfinityEdge']},
                {'character_id':'DA_18_Varus','tier':1}],
                'traits':[{'name':'DA_18_Defender','tier_current':1,'num_units':3}]}
            enriched = output_player(row, True, {**info, 'history': info['history18']})
            player['units'][:2] = enriched['units']
            player['traits'] = enriched['traits']
    members = []
    for self, name, role, records in [(True,'示例 · 我的战绩','房主',games),(False,'示例 · 小队成员','成员',games[1:])]:
        members.append({'name':name, 'isSelf':self, 'role':role, 'history':records, 'error':'',
                        'profile':{'tag':'DEMO' if self else 'TEAM','level':78 if self else None},
                        'summary':summary(records), 'summaryQueue':summary(records,1100)})
    return {'connected':True, 'checkedAt':1788147600000, 'revision':1, 'membersRevision':1,
            'party':{'quality':'snapshot','phase':'SocialMode','mode':'匹配','queue':1090,'at':1788147600000,'count':2},
            'members':members}

if __name__ == '__main__':
    data = sample()
    since = round(time()*1000)
    calls = 0
    def snapshot():
        global calls
        calls += 1
        return data
    def room():
        if stage_mini == 'offline':
            return {'connected':False}
        if stage_mini == 'matching':
            return dict(data, members=[], party=dict(data['party'],phase='Matchmaking'))
        return {k:v for k,v in data.items() if k != 'members'}
    def change(stage):
        global data
        if stage == 'leave':
            data = dict(data, revision=2, membersRevision=2, members=data['members'][:1],
                        party={'quality':'no_party','phase':'Frontend','mode':'','queue':0})
        elif stage == 'ranked':
            data = dict(data, revision=3, membersRevision=3,
                        party={'quality':'snapshot','phase':'SocialMode','mode':'排位','queue':1100,'count':1})
        elif stage == 'queue_only':
            data = dict(data, revision=4, party=dict(data['party'], mode='匹配', queue=1090))
        return calls
    stage_mini = None
    mini_at = 0
    def mini_change(stage):
        global stage_mini, mini_at
        stage_mini = stage
        mini_at = round(time()*1000)
    def watch():
        if stage_mini:
            return {'connected':stage_mini != 'offline', 'activity':{
                'state': {'stale':'ready'}.get(stage_mini,stage_mini),
                'at': mini_at - (60000 if stage_mini == 'stale' else 0)}}
        return {'connected':True,'activity':{'state':'ready','at':since}}
    def search(term):
        if term == '示例检索#DEMO':
            return {'member':dict(data['members'][1], name='示例检索', profile={'tag':'DEMO','level':41})}
        return {'error':'此人不在本机可查范围。'}
    from opgg import PublicMeta
    import json
    named = json.loads((Path(__file__).resolve().parents[1]/'assets/opgg.zh.json').read_text(encoding='utf-8'))
    meta = PublicMeta(named)
    with server_for(0, snapshot, watch=watch, room=room, reload=snapshot, search=search, opgg=meta.get) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            print('UI fixture: synthetic data, not live TFT history', flush=True)
            smoke(f'http://127.0.0.1:{server.server_port}/', sys.argv[1] if len(sys.argv)>1 else None,
                  room_change=change, fixture_search=True, opgg='--local-only' not in sys.argv,
                  mini_change=mini_change, history_catalog=data['members'][0]['history'][0]['set'] == 18)
        finally:
            server.shutdown()
            thread.join()
