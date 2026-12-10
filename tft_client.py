"""Read-only adapter for Tencent's standalone Windows TFT client."""
import base64
import http.client
import json
import os
import re
import ssl
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from time import monotonic, time

from tft_model import confirmed_roster, label, number, obj, parse_activity, parse_history, parse_log, player_id, player_query, summary
from win_process import read_client_commands

PARTY = '/lol-lobby/v1/parties/player'
SELF = '/lol-summoner/v1/current-summoner'
HISTORY = '/lol-match-history/v1/products/tft/'
ID_PATH = re.compile(r'(/lol-summoner/v2/summoners/puuid/|/lol-match-history/v1/products/tft/)[\w-]{1,128}(/matches)?', re.ASCII)
MAX_RESPONSE = 12 * 1024 * 1024


class ClientError(Exception):
    pass


def history_path(identifier):
    if not player_id(identifier):
        raise ValueError('Invalid player identifier')
    return f'{HISTORY}{identifier}/matches'


class Connection:
    def __init__(self, port, token):
        if not isinstance(port, int) or not 1 <= port <= 65535 or not re.fullmatch(r'[\w-]{1,256}', token, re.ASCII):
            raise ValueError('Invalid local credentials')
        self.port = port
        self.auth = 'Basic ' + base64.b64encode(f'riot:{token}'.encode('ascii')).decode('ascii')
        # The game's local, randomly assigned HTTPS listener uses a self-signed cert.
        # No redirects, configured proxy, other host, or arbitrary path is permitted.
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.context.check_hostname = False
        self.context.verify_mode = ssl.CERT_NONE

    def get(self, path):
        if path not in {SELF, PARTY}:
            m = ID_PATH.fullmatch(path)
            if not m or (m[1] == HISTORY) != bool(m[2]):
                raise ValueError('Unsupported local endpoint')
        c = http.client.HTTPSConnection('127.0.0.1', self.port, timeout=4, context=self.context)
        try:
            c.request('GET', path, headers={'Authorization': self.auth, 'Accept': 'application/json'})
            response = c.getresponse()
            if response.status != 200:
                raise ClientError(f'HTTP {response.status}')
            data = response.read(MAX_RESPONSE+1)
            if len(data) > MAX_RESPONSE:
                raise ClientError('客户端响应超出大小上限')
            return obj(json.loads(data))
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            raise ClientError('本机接口未响应或数据格式异常') from None
        finally:
            c.close()


def discover():
    if sys.platform != 'win32':
        raise ClientError('请在运行国服云顶独立客户端的 Windows 上启动。')
    detected = False
    try:
        for cmd in read_client_commands():
            detected = True
            if not cmd:
                continue
            port = re.search(r'\bLeagueClientPort\s*=\s*"?([0-9]{1,5})(?=["\s]|$)', cmd, re.I)
            token = re.search(r'\bLeagueClientAuthToken\s*=\s*"?([A-Za-z0-9_-]{1,256})(?=["\s]|$)', cmd, re.I)
            if port and token:
                try:
                    return Connection(int(port[1]), token[1])
                except ValueError:
                    continue
    except (OSError, AttributeError):
        raise ClientError('无法查询本机的云顶独立客户端进程。') from None
    if detected:
        raise ClientError('已检测到云顶独立客户端，但无法读取本机连接信息。')
    raise ClientError('当前桌面会话未检测到国服云顶独立客户端。请打开并登录后刷新。')


def read_log(path, cap=8*1024*1024):
    try:
        with path.open('rb') as handle:
            size = handle.seek(0, os.SEEK_END)
            offset = max(0, size - cap)
            handle.seek(offset)
            data = handle.read(cap)
        parts = data.split(b'\n')
        if offset:
            parts = parts[1:]
        return [x.decode('utf-8-sig', 'replace').rstrip('\r') for x in parts[:-1]]
    except OSError:
        return []


def _member(local, row, self_id, account, queue, catalog, index, *, identities=None):
    u = row['puuid']
    is_self = u == self_id
    profile = account if is_self else {}
    if not is_self:
        try:
            found = local.get('/lol-summoner/v2/summoners/puuid/' + u)
            if found.get('puuid') == u:
                profile = found
        except ClientError:
            pass
    name = label(profile.get('gameName') or profile.get('displayName') or profile.get('name'))
    tag = label(profile.get('tagLine'), 16)
    if identities is not None and name:
        identities.add((u, name, tag))
    error = ''
    try:
        raw = local.get(history_path(u))
        if not isinstance(raw.get('games'), (list, dict)):
            raise ClientError('战绩响应没有对局列表')
        games = parse_history(raw, u, catalog, identities=identities)
        if raw.get('games') and not games:
            error = '无法在返回的对局里核对到这位棋手'
    except ClientError as exc:
        games, error = [], str(exc)
    if not name:
        name = next((p['name'] for g in games for p in g['participants'] if p['queried'] and p['name'] != '未知棋手'), '')
        name = name or row.get('name', '')
    level = number(profile.get('summonerLevel'))
    if not tag:
        tag = next((p['tag'] for g in games for p in g['participants'] if p['queried'] and p['tag']), '')
        tag = tag or row.get('tag', '')
    return {'name': name or ('我' if is_self else f'队友 {index}'), 'isSelf': is_self,
            'profile': {'tag':tag, 'level':level if level > 0 else None},
            'role': '房主' if row.get('role') == 'LEADER' else ('成员' if not is_self else '本人'),
            'error': error, 'history': games, 'summary': summary(games),
            'summaryQueue': summary(games, queue) if queue else None}


def room_state(local, account, log):
    me = player_id(account.get('puuid'))
    if not me:
        raise ClientError('云顶客户端已打开，但未能读取登录账号。')
    refs = {}
    if log['phase'] in {'SocialMode', 'Matchmaking'}:
        try:
            refs = local.get(PARTY)
        except ClientError:
            pass
    players, quality = confirmed_roster(log, refs, me)
    ordered = sorted(players, key=lambda row: row['puuid'] != me) if players else [{'puuid': me}]
    outside = log['phase'] == 'Frontend'
    party = {'quality': quality, 'phase': log['phase'], 'mode': '' if outside else log['mode'], 'queue': 0 if outside else log['queue'],
             'at': log['at'] if players else 0, 'count': len(players) if players else None}
    return me, ordered, party


def collect(local, path, catalog=None):
    account = local.get(SELF)
    me, ordered, party = room_state(local, account, parse_log(read_log(path)))
    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(executor.map(lambda pair: _member(local, pair[1], me, account, party['queue'], catalog, pair[0]), enumerate(ordered, 1)))
    return {'connected': True, 'checkedAt': round(time()*1000), 'party': party, 'members': results}


def log_path():
    return Path(os.environ.get('LOCALAPPDATA', '')) / 'TFT/Saved/Logs/TFT.log'


class LiveDesk:
    """Room reads never wait for history. Cache account histories only in memory."""
    def __init__(self, path, catalog, room_ttl=.75):
        self.path = path
        self.catalog = catalog
        self.room_ttl = room_ttl
        self.room_lock, self.history_lock = Lock(), Lock()
        self.state, self.at = None, 0
        self.log_key, self.log = None, None
        self.room_key, self.members_key = None, None
        self.revision = self.members_revision = 0
        self.cache, self.client_key = {}, None

    def _read_room(self, force=False):
        with self.room_lock:
            if not force and self.state and monotonic()-self.at < self.room_ttl:
                return self.state
            local, account, me, ordered, party = None, {}, '', [], {}
            data = {'connected':False, 'checkedAt':round(time()*1000), 'party':party}
            try:
                local = discover()
                account = local.get(SELF)
                try:
                    st = self.path.stat()
                    key = (st.st_ino, st.st_size, st.st_mtime_ns)
                except OSError:
                    key = None
                if self.log is None or key != self.log_key:
                    self.log = parse_log(read_log(self.path))
                    self.log_key = key
                me, ordered, party = room_state(local, account, self.log)
                data.update(connected=True, party=party)
            except ClientError as exc:
                data['error'] = str(exc)
            identity = (getattr(local,'port',None), getattr(local,'auth',None), me)
            members = (identity, tuple((r['puuid'],r.get('role')) for r in ordered))
            room_key = (members, tuple((k,v) for k,v in party.items() if k != 'at'),data.get('error'))
            if members != self.members_key:
                self.members_revision += 1
                self.members_key = members
            if room_key != self.room_key:
                self.revision += 1
                self.room_key = room_key
            data.update(revision=self.revision,membersRevision=self.members_revision)
            self.state = data, local, account, me, ordered, identity
            self.at = monotonic()
            return self.state

    def room(self):
        return self._read_room()[0]

    def _store_member(self, row, result):
        member, identities = result
        self.cache[row['puuid']] = (monotonic() + (5 if member['error'] else 60), member, identities)

    def _load_roster(self, state, force=False):
        """Caller holds history_lock; only confirmed roster histories seed searches."""
        data, local, account, me, ordered, identity = state
        if identity != self.client_key:
            self.cache, self.client_key = {}, identity
        queue = data['party'].get('queue')
        now = monotonic()
        missing = [(i, row) for i, row in enumerate(ordered, 1)
                   if force or row['puuid'] not in self.cache or now >= self.cache[row['puuid']][0]]
        if missing:
            def load(pair):
                index, row = pair
                identities = set()
                return _member(local, row, me, account, queue, self.catalog, index, identities=identities), identities

            with ThreadPoolExecutor(max_workers=3) as executor:
                for (_, row), result in zip(missing, executor.map(load, missing)):
                    self._store_member(row, result)
        # Retain all active members even if their error TTL expires before other entries.
        roster = {row['puuid'] for row in ordered}
        if len(self.cache) > 32:
            self.cache = dict(sorted(self.cache.items(), key=lambda p: (p[0] in roster, p[1][0]))[-32:])
        return queue

    def _snapshot_member(self, row, queue):
        member = self.cache[row['puuid']][1]
        role = '房主' if row.get('role') == 'LEADER' else ('本人' if member['isSelf'] else '成员')
        return dict(member, role=role, summaryQueue=summary(member['history'], queue) if queue else None)

    def snapshot(self, force=False):
        state = self._read_room(force)
        with self.history_lock:
            queue = self._load_roster(state, force)
            return dict(state[0], members=[self._snapshot_member(row, queue) for row in state[4]])

    def search(self, query):
        parsed = player_query(query)
        if not parsed:
            return {'error': '请输入棋手名称或完整的 Riot ID（名称#标签）。'}
        name, tag = (part.casefold() for part in parsed)
        state = self._read_room()
        data, local, account, me, ordered, _ = state
        if not data['connected']:
            return {'error': data['error']}
        with self.history_lock:
            queue = self._load_roster(state)
            roster = {row['puuid']: row for row in ordered}
            candidates = {}
            for puuid in roster:
                for identifier, alias, alias_tag in self.cache[puuid][2]:
                    if alias.casefold() == name and (not tag or alias_tag.casefold() == tag):
                        candidates[identifier] = (alias, alias_tag)
            if not candidates:
                return {'error': '未在本机房间或已读取的近期对局中找到该棋手；当前不支持全服搜索。'}
            if len(candidates) != 1:
                return {'error': '本机记录有重名棋手，请输入完整的 Riot ID（名称#标签）。' if not tag else
                                 '本机记录中的 Riot ID 对应多位棋手，无法安全确认。'}
            identifier, (alias, alias_tag) = next(iter(candidates.items()))
            if identifier in roster:
                member = self._snapshot_member(roster[identifier], queue)
            else:
                row = {'puuid': identifier, 'name': alias, 'tag': alias_tag}
                cached = self.cache.get(identifier)
                if not cached or monotonic() >= cached[0]:
                    self._store_member(row, (_member(local, row, me, account, queue, self.catalog, 1), set()))
                member = self._snapshot_member(row, queue)
                member['role'] = '历史棋手'
            if member['error']:
                return {'error': '本机客户端未能读取此棋手的战绩。'}
            return {'member': member}


def activity():
    now = round(time()*1000)
    try:
        discover()
    except ClientError:
        return {'connected':False, 'checkedAt':now, 'activity':{'state':'','at':0}}
    path = Path(os.environ.get('LOCALAPPDATA', '')) / 'TFT/Saved/Logs/TFT.log'
    return {'connected':True, 'checkedAt':now, 'activity':parse_activity(read_log(path, 256*1024), now)}


def live(catalog):
    log = Path(os.environ.get('LOCALAPPDATA', '')) / 'TFT/Saved/Logs/TFT.log'
    try:
        return collect(discover(), log, catalog)
    except ClientError as exc:
        return {'connected': False, 'checkedAt': round(time()*1000), 'error': str(exc), 'party': {}, 'members': []}
