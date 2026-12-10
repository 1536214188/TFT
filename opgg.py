"""On-demand public TFT data. No game client state or user query enters this module."""
import json
import re
import threading
from html.parser import HTMLParser
from math import isfinite
from time import monotonic
from urllib.request import HTTPRedirectHandler, Request, build_opener

MCP_URL = 'https://mcp-api.op.gg/mcp'
VERSION = '2025-06-18'
TOOLS = {'decks': ('tft_list_meta_decks', {}), 'augments': ('tft_list_augments', {'lang': 'zh_CN'})}
LIMIT = 2_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_message(response):
    if response.headers.get('Content-Type', '').startswith('text/event-stream'):
        size, lines = 0, []
        while chunk := response.readline(LIMIT - size + 1):
            size += len(chunk)
            if size > LIMIT:
                raise ValueError('MCP response too large')
            if chunk.startswith(b'data:'):
                lines.append(chunk[5:].strip())
            elif not chunk.strip() and lines:
                return json.loads(b'\n'.join(lines))
        return json.loads(b'\n'.join(lines)) if lines else None
    body = response.read(LIMIT + 1)
    if len(body) > LIMIT:
        raise ValueError('MCP response too large')
    return json.loads(body) if body else None


def call_tool(kind, opening=None):
    name, args = TOOLS[kind]
    opening = opening or build_opener(NoRedirect()).open
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream',
               'MCP-Protocol-Version': VERSION}

    def rpc(method, params, rid=None):
        msg = {'jsonrpc': '2.0', 'method': method, 'params': params}
        if rid is not None:
            msg['id'] = rid
        with opening(Request(MCP_URL, json.dumps(msg).encode(), headers), timeout=7) as r:
            if method == 'initialize' and (sid := r.headers.get('Mcp-Session-Id')):
                if not 0 < len(sid) <= 512 or not all(33 <= ord(c) <= 126 for c in sid):
                    raise ValueError('Bad MCP session')
                headers['Mcp-Session-Id'] = sid
            if rid is None and r.status in (202, 204):
                return None
            data = read_message(r)
        if rid is None:
            return None
        if not isinstance(data, dict) or data.get('id') != rid or 'result' not in data:
            raise ValueError('Unexpected MCP response')
        return data['result']

    try:
        init = rpc('initialize', {'protocolVersion': VERSION, 'capabilities': {},
                                  'clientInfo': {'name': 'TFT Desk', 'version': '0.4.1'}}, 1)
        if init.get('protocolVersion') != VERSION:
            raise ValueError('Unexpected MCP protocol version')
        rpc('notifications/initialized', {})
        result = rpc('tools/call', {'name': name, 'arguments': args}, 2)
        if result.get('isError'):
            raise ValueError('OP.GG rejected request')
        for content in result.get('content', []):
            if content.get('type') == 'text':
                return json.loads(content['text'])
        raise ValueError('OP.GG returned no data')
    finally:
        if 'Mcp-Session-Id' in headers:
            try:
                with opening(Request(MCP_URL, headers=headers, method='DELETE'), timeout=2):
                    pass
            except OSError:
                pass


def obj(v):
    return v if isinstance(v, dict) else {}


def seq(v):
    return v if isinstance(v, list) else []


def text(v, limit=160):
    return v.strip()[:limit] if isinstance(v, str) else ''


def integer(v, lo, hi):
    if isinstance(v, str) and re.fullmatch(r'[0-9]{1,4}', v):
        v = int(v)
    return v if type(v) is int and lo <= v <= hi else None


def number(v, lo, hi):
    return v if type(v) in (int, float) and lo <= v <= hi and isfinite(v) else None


def decks(payload, names):
    def label(kind, key):
        return names.get(kind, {}).get(key) or key

    def units(values):
        rows = []
        for unit in map(obj, seq(values)[:20]):
            key = text(unit.get('key') or unit.get('characterId'))
            if not key:
                continue
            coords = obj(unit.get('cell'))
            x, y = integer(coords.get('x'), 1, 7), integer(coords.get('y'), 1, 4)
            rows.append({'id': key, 'name': label('units', key), 'tier': integer(unit.get('tier'), 1, 4),
                         'portrait': names.get('portraits', {}).get(key), 'core': unit.get('isCore') is True,
                         'items': [label('items', item) for v in seq(unit.get('items'))[:5] if (item := text(v))],
                         'cell': [x, y] if x is not None and y is not None else None})
        return rows

    def traits(values):
        return [{'id': key, 'name': label('traits', key), 'size': integer(t.get('numUnits'), 1, 20),
                 'style': integer(t.get('style'), 0, 6)} for t in map(obj, seq(values)[:30]) if (key := text(t.get('key')))]

    def stage(value):
        value = obj(value)
        rows = units(value.get('units'))
        return {'level': integer(value.get('level'), 1, 20), 'units': rows, 'traits': traits(value.get('traits'))} if rows else None

    if not isinstance(obj(payload).get('data'), list):
        raise ValueError('Invalid deck payload')
    rows, found = [], set()
    for deck in map(obj, payload['data'][:100]):
        key = text(deck.get('id'))
        local = obj(deck.get('name'))
        name = text(local.get('zh_CN') or local.get('en_US') or deck.get('name'))
        if not key or key in found or not name:
            continue
        found.add(key)
        stat = obj(deck.get('stat'))
        sample = obj(stat.get('deck'))
        tag = text(stat.get('opTier'), 6)
        team = text(deck.get('teamCode'))
        season = re.search(r'TFTSet(\d{1,3})$', team)
        rows.append({'id': key, 'name': name, 'set': int(season[1]) if season else None,
                     'tier': tag if tag in {'OP', 'S', 'A', 'B', 'C', 'D'} else None,
                     'units': units(deck.get('units')), 'traits': traits(deck.get('traits')),
                     'stats': {**{k: number(sample.get(k), 0, 1) for k in ('top4Rate', 'winRate', 'pickRate')},
                               'avgPlacement': number(sample.get('avgPlacement'), 1, 8),
                               'compsCount': integer(sample.get('compsCount'), 0, 100_000_000)},
                     'early': stage(deck.get('early')), 'middle': stage(deck.get('middle'))})
    if payload['data'] and not rows:
        raise ValueError('No recognizable decks')
    return {'rows': rows, 'asOf': text(obj(payload.get('metadata')).get('gameStatDateTime'), 40)}


class Plain(HTMLParser):
    def __init__(self, value):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.feed(value)
        self.close()

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == 'br':
            self.parts.append('\n')


def augments(payload, names=None):
    headers = seq(obj(payload).get('headers'))
    fields = ['apiName', 'name', 'tier', 'desc']
    cols = [headers.index(k) for k in fields]
    if not isinstance(payload.get('rows'), list):
        raise ValueError('Invalid augment payload')
    result, found = [], set()
    for row in payload['rows'][:1500]:
        if not isinstance(row, list) or len(row) <= max(cols):
            continue
        key, name, tier, desc = (text(row[i], 3000) for i in cols)
        if key and name and key not in found:
            found.add(key)
            entry = {'id': key, 'name': name, 'tier': 'prismatic' if tier == 'prism' else tier, 'desc': ''.join(Plain(desc).parts).strip()}
            slot = (names or {}).get('portraits', {}).get(key)
            if slot is not None:
                entry['portrait'] = slot
            result.append(entry)
    if payload['rows'] and not result:
        raise ValueError('No recognizable augments')
    return {'rows': result}


class PublicMeta:
    def __init__(self, names, upstream=call_tool):
        self.names = names
        self.upstream = upstream
        self.locks = {k: threading.Lock() for k in TOOLS}
        self.cache = {}

    def get(self, kind, force=False):
        with self.locks[kind]:
            value, last, stale = self.cache.get(kind, (None, -300, False))
            now = monotonic()
            if now - last < (30 if stale or force else 300):
                if value is None:
                    raise OSError('Unavailable')
                return dict(value, stale=stale)
            try:
                raw = self.upstream(kind)
                value = decks(raw, self.names) if kind == 'decks' else augments(raw, self.names)
                stale = False
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                stale = True
            self.cache[kind] = value, monotonic(), stale
            if value is None:
                raise OSError('Unavailable')
            return dict(value, stale=stale)
