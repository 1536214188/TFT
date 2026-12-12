"""Normalize local TFT data. Raw records and identifiers stay in the adapter."""
import json
import re
from datetime import datetime, timezone

QUEUES = {1090: '匹配', 1100: '排位', 1130: '狂暴模式', 1160: '双人作战'}
PHASE = re.compile(r'Entering LobbyState\[ETFTLobbyState::(\w+)\]')
SELECT = re.compile(r'Selecting GameMode\[([^\]]{1,100})\] with QueueId\[(\d+)\]')
ACTIVE = re.compile(r'(?:Setting ActiveQueueId|Loading lobby;[^\r\n]*?ActiveQueueId)=\[(\d+)\]')
STAMP = re.compile(r'^\[(\d{4}\.\d{2}\.\d{2}-\d{2}\.\d{2}\.\d{2}:\d{3})\]')
READY = re.compile(r'\bMatch found, showing AFK Check Modal\b', re.I)
READY_END = re.compile(r'\b(?:Accepted match|Match accepted successfully)\b', re.I)


def obj(value):
    return value if isinstance(value, dict) else {}


def seq(value):
    return value if isinstance(value, list) else []


def number(value, default=0):
    try:
        return int(value) if not isinstance(value, bool) else default
    except (ValueError, TypeError, OverflowError):
        return default


def label(value, limit=100):
    if not isinstance(value, str):
        return ''
    return ''.join(x for x in value if x.isprintable())[:limit].strip()


def queue_name(queue):
    return QUEUES.get(queue, f'队列 {queue}' if queue else '未知队列')


def player_id(value):
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}', value) else ''


def player_query(value):
    if not isinstance(value, str) or not value.isprintable() or len(value) > 117:
        return None
    name, sep, tag = value.strip().partition('#')
    name, tag = name.strip(), tag.strip()
    if not 1 <= len(name) <= 100 or (sep and (not 1 <= len(tag) <= 16 or '#' in tag)):
        return None
    return name, tag


def timestamp(line):
    m = STAMP.match(line)
    try:
        if m:
            return round(datetime.strptime(m[1], '%Y.%m.%d-%H.%M.%S:%f').replace(tzinfo=timezone.utc).timestamp()*1000)
    except ValueError:
        pass
    return 0


def parse_activity(lines, now_ms):
    state, at = '', 0
    for line in lines:
        if READY.search(line):
            state, at = 'ready', timestamp(line)
        elif READY_END.search(line):
            state, at = 'accepted', timestamp(line)
        elif PHASE.search(line):
            state, at = '', 0
    if at <= 0 or not 0 <= now_ms - at <= (30000 if state == 'ready' else 180000):
        return {'state':'', 'at':0}
    return {'state':state, 'at':at}


def parse_log(lines):
    phase, party, mode, queue, at = '', {}, '', 0, 0
    for line in lines:
        if m := PHASE.search(line):
            phase = m[1]
            if phase == 'Frontend':
                party, mode, queue, at = {}, '', 0, 0
        if m := SELECT.search(line):
            mode, queue = label(m[1]), number(m[2])
        if (m := ACTIVE.search(line)) and number(m[1]) != queue:
            queue = number(m[1])
            mode = queue_name(queue) if queue else ''
        if '"currentParty"' not in line:
            continue
        start, end = line.find('{'), line.rfind('}')
        if start < 0 or end <= start:
            continue
        try:
            payload = obj(json.loads(line[start:end+1]))
        except (ValueError, RecursionError):
            continue
        player = obj(payload.get('player'))
        if 'currentParty' not in player:
            continue
        p = obj(player['currentParty'])
        if p and p.get('product') != 'tft':
            continue
        party = {'id': label(p.get('partyId')), 'players': []} if p else {}
        at = timestamp(line) if party else 0
        used = set()
        for row in seq(p.get('players')):
            row = obj(row)
            u = player_id(row.get('puuid'))
            if u and u not in used:
                used.add(u)
                party['players'].append({'puuid': u, 'role': label(row.get('role'), 24)})
    return {'party': party, 'mode': mode, 'queue': queue, 'phase': phase, 'at': at}


def confirmed_roster(log, response, self_id):
    if log['phase'] not in {'SocialMode', 'Matchmaking'}:
        return [], 'no_party' if log['phase'] else 'unconfirmed'
    party = log['party']
    if not party or not party.get('id') or not self_id:
        return [], 'unconfirmed'
    response = obj(response)
    refs = seq(response.get('parties')) or list(obj(response.get('parties')).values())
    matched = any(obj(ref).get('partyId') == party['id'] and obj(ref).get('puuid', self_id) == self_id for ref in refs)
    current = obj(response.get('currentParty'))
    if not matched and not (current.get('product') == 'tft' and current.get('partyId') == party['id']):
        return [], 'unconfirmed'
    players = party['players'][:8]
    if not any(x['puuid'] == self_id for x in players):
        return [], 'unconfirmed'
    return players, 'snapshot'


def participant_alias(row):
    return (label(row.get('riotIdGameName') or row.get('riotIdName') or row.get('gameName')),
            label(row.get('riotIdTagline') or row.get('riotIdTagLine'), 16))


def output_player(row, queried, catalog):
    history = obj(catalog.get('history'))
    def named(kind, key):
        private = obj(obj(history.get(kind)).get(key))
        return private.get('name') or obj(catalog.get(kind)).get(key, key)

    unit_meta = obj(history.get('units'))
    item_meta = obj(history.get('items'))
    trait_meta = obj(history.get('traits'))
    name, tag = participant_alias(row)
    units = []
    for unit in seq(row.get('units'))[:36]:
        unit = obj(unit)
        key = label(unit.get('character_id') or unit.get('characterId'))
        if key:
            item_ids = [s for i in seq(unit.get('itemNames'))[:8] if (s := label(i))]
            meta = obj(unit_meta.get(key))
            item_details = [{'name': named('items', item_id),
                             'icon': label(obj(item_meta.get(item_id)).get('icon')),
                             'description': label(obj(item_meta.get(item_id)).get('description'), 1600)}
                            for item_id in item_ids]
            cost = number(meta.get('cost'))
            units.append({'id': key, 'name': named('units', key), 'tier': number(unit.get('tier')),
                          'items': [named('items', item) for item in item_ids], 'itemIds': item_ids,
                          'itemMetadata': item_details, 'cost': cost or None,
                          'icon': label(meta.get('icon')), 'ability': obj(meta.get('ability')),
                          'traits': [named('traits', x) for x in seq(meta.get('traits')) if label(x)],
                          'portrait': number(named('portraits', key), -1)})
    traits = []
    for trait in seq(row.get('traits'))[:48]:
        trait = obj(trait)
        key = label(trait.get('name'))
        tier = number(trait.get('tier_current') or trait.get('tierCurrent'))
        if key and tier > 0:
            meta = obj(trait_meta.get(key))
            traits.append({'id': key, 'name': named('traits', key), 'tier': tier,
                           'size': number(trait.get('num_units') or trait.get('numUnits')), 'icon': label(meta.get('icon')),
                           'description': label(meta.get('description'), 1600), 'levels': seq(meta.get('levels')),
                           'champions': seq(meta.get('champions'))})
    raw_augments = row.get('augments')
    augments = None
    if isinstance(raw_augments, list):
        resolved = [label(named('items', key)) or key for key in raw_augments[:12] if player_id(key)]
        # An explicit empty list is different from unavailable or unreadable data.
        if resolved or not raw_augments:
            augments = resolved
    return {'name': name or '未知棋手', 'tag': tag if queried else '',
            'queried': bool(queried), 'placement': number(row.get('placement')),
            'level': number(row.get('level')), 'units': units, 'traits': traits, 'augments': augments}


def parse_history(payload, queried_id, catalog=None, *, identities=None):
    if not player_id(queried_id):
        return []
    catalog = obj(catalog)
    raw = obj(payload).get('games')
    seen, rows = set(), []
    for entry in seq(obj(raw).get('games') if isinstance(raw, dict) else raw)[:100]:
        entry = obj(entry)
        game = entry.get('json', entry)
        if isinstance(game, str):
            try:
                game = json.loads(game)
            except (ValueError, RecursionError):
                continue
        g = obj(game)
        key = obj(entry.get('metadata')).get('match_id') or g.get('gameId') or g.get('game_id')
        if not isinstance(key, (int, str)) or not key or key in seen:
            continue
        participants = [obj(x) for x in seq(g.get('participants'))[:16]]
        found = [p for p in participants if p.get('puuid') == queried_id]
        if len(found) != 1 or not 1 <= (placement := number(found[0].get('placement'))) <= 8:
            continue
        seen.add(key)
        queue = number(g.get('queue_id') or g.get('queueId'))
        at = number(g.get('game_datetime') or g.get('gameCreation'))
        board_rows = [p for p in participants if 1 <= number(p.get('placement')) <= 8]
        if identities is not None:
            # Only index identities from matches verified to contain the source member.
            for p in board_rows:
                puuid = player_id(p.get('puuid'))
                name, tag = participant_alias(p)
                if puuid and name:
                    identities.add((puuid, name, tag))
        set_number = number(g.get('tft_set_number'))
        metadata = catalog.get('history18' if set_number == 18 else 'history')
        game_catalog = {**catalog, 'history': metadata if set_number == obj(metadata).get('set') else {}}
        board = [output_player(p, p.get('puuid') == queried_id, game_catalog) for p in board_rows]
        board.sort(key=lambda x: x['placement'])
        rows.append({'queue': queue, 'mode': queue_name(queue), 'at': at if 0 < at < 4_200_000_000_000 else 0,
                     'duration': max(0, number(g.get('game_length') or g.get('gameDuration'))), 'placement': placement,
                     'set': set_number, 'participants': board})
    return sorted(rows, key=lambda x: x['at'], reverse=True)


def summary(matches, queue=None):
    places = [g['placement'] for g in matches if queue is None or queue == g['queue']]
    return {'count': len(places), 'average': round(sum(places)/len(places), 2) if places else None,
            'top4': sum(x <= 4 for x in places), 'wins': places.count(1)}
