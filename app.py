"""弈册 — a single-machine, read-only TFT dashboard."""
import argparse
import json
import os
import re
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic, time
from urllib.parse import parse_qs

from tft_client import LiveDesk, activity, live, log_path
from tft_model import player_query
from app_window import launch_window, Companion
from opgg import PublicMeta, TOOLS

ROOT = Path(__file__).resolve().parent
ASSETS = {'/': ('index.html', 'text/html; charset=utf-8'),
          '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
          '/history.js': ('history.js', 'text/javascript; charset=utf-8'),
          '/player.js': ('player.js', 'text/javascript; charset=utf-8'),
          '/history.css': ('history.css', 'text/css; charset=utf-8'),
          '/akari.css': ('akari.css', 'text/css; charset=utf-8'),
          '/theme-presets.css': ('theme-presets.css', 'text/css; charset=utf-8'),
          '/theme.js': ('theme.js', 'text/javascript; charset=utf-8'),

          '/workspace.js': ('workspace.js', 'text/javascript; charset=utf-8'),
          '/workspace.css': ('workspace.css', 'text/css; charset=utf-8'),
          '/opgg': ('opgg.html', 'text/html; charset=utf-8'),
          '/opgg.js': ('opgg.js', 'text/javascript; charset=utf-8'),
          '/opgg.css': ('opgg.css', 'text/css; charset=utf-8'),
          '/opgg-open.js': ('opgg-open.js', 'text/javascript; charset=utf-8'),
          '/opgg-portraits.webp': ('opgg-portraits.webp', 'image/webp'),
          '/mini': ('mini.html', 'text/html; charset=utf-8'),
          '/mini.css': ('mini.css', 'text/css; charset=utf-8'),
          '/mini.js': ('mini.js', 'text/javascript; charset=utf-8'),
          '/style.css': ('desktop.css', 'text/css; charset=utf-8'),
          '/portraits.webp': ('portraits.webp', 'image/webp')}


def catalog():
    try:
        names = json.loads((ROOT/'assets/catalog.zh.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        names = {}
    try:
        names['portraits'] = json.loads((ROOT/'assets/portraits.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    try:
        history = json.loads((ROOT/'assets/history.zh.json').read_text(encoding='utf-8'))
        if isinstance(history, dict) and history.get('version') == '16.24.1' and history.get('set') == 19:
            names['history'] = history
            for kind in ('units', 'items', 'traits'):
                localized = names.setdefault(kind, {})
                for key, value in history.get(kind, {}).items():
                    if isinstance(value, dict) and value.get('name'):
                        localized.setdefault(key, value['name'])
    except (OSError, ValueError):
        pass
    try:
        history = json.loads((ROOT/'assets/history-s18.zh.json').read_text(encoding='utf-8'))
        if isinstance(history, dict) and history.get('set') == 18:
            names['history18'] = history
    except (OSError, ValueError):
        pass
    return names


def build_lookup(names):
    portraits = names.get('portraits', {})
    return {kind:[[key, text, portraits.get(key, -1)] if kind == 'units' else [key, text]
                  for key, text in sorted(names.get(kind, {}).items())]
            for kind in ('units', 'traits', 'items')}


THEMES = frozenset(('default', 'light', 'sakura', 'butter', 'mint', 'dark', 'graphite', 'cyber', 'aurora'))


def server_for(port, load, watch=activity, names=None, room=None, reload=None, search=None, appearance_path=None,
               opgg=None, opgg_refresh=None, companion=None, mini=None, history_icon_root=None):
    cache = {}
    windows = {'opgg': companion, 'mini': mini}
    window_paths = {f'/api/{key}/window': (key, window) for key, window in windows.items()}
    window_actions = {f'{path}/{action}': (key, window, action)
                      for path, (key, window) in window_paths.items() if window is not None
                      for action in ('open', 'pin')}
    appearance_lock = threading.Lock()
    theme = 'light'
    if appearance_path is not None:
        try:
            with appearance_path.open(encoding='utf-8') as file:
                candidate = json.loads(file.read(256)).get('theme')
            if isinstance(candidate, str) and candidate in THEMES:
                theme = candidate
        except (OSError, ValueError, AttributeError):
            pass
    loads = {'/api/snapshot':(load, 4, threading.Lock()),
             '/api/activity':(watch, 1, threading.Lock()),
             '/api/catalog':(lambda: build_lookup(names if names is not None else catalog()), 3600, threading.Lock())}
    if room is not None:
        loads['/api/room'] = (room, 0, threading.Lock())
        loads['/api/snapshot'] = (load, 0, threading.Lock())
    if reload is not None:
        loads['/api/snapshot?refresh=1'] = (reload, 0, loads['/api/snapshot'][2])

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def reply(self, status, data=b'', content='text/plain; charset=utf-8'):
            self.send_response(status)
            self.send_header('Content-Type', content)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
            self.end_headers()
            try:
                self.wfile.write(data)
            except OSError:
                pass

        def do_POST(self):
            if self.path in window_actions:
                key, window, action = window_actions[self.path]
                if not self.trusted_origin() or self.headers.get('X-TFT-Desk') != '1':
                    self.reply(403)
                    return
                try:
                    if action == 'open':
                        window.open(f'http://127.0.0.1:{self.server.server_port}/{key}')
                        result = {'opened': True}
                    else:
                        result = {'pinned': window.toggle_pin()}
                except OSError:
                    self.json_reply(503, {'error': '无法操作小窗。'})
                else:
                    self.json_reply(200, result)
                return
            self.reply(405)

        def json_reply(self, status, data):
            self.reply(status, json.dumps(data, ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8')

        def trusted_origin(self):
            allowed = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            host = self.headers.get('Host')
            origin = self.headers.get('Origin')
            return host in allowed and (not origin or origin == f'http://{host}') and self.headers.get('Sec-Fetch-Site') != 'cross-site'

        def do_PUT(self):
            nonlocal theme
            if self.path != '/api/appearance':
                self.reply(405)
                return
            if not self.trusted_origin() or self.headers.get('X-TFT-Desk') != '1':
                self.reply(403)
                return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 128 or self.headers.get_content_type() != 'application/json':
                    raise ValueError
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict) or set(data) != {'theme'}:
                    raise ValueError
                value = data['theme']
                if not isinstance(value, str) or value not in THEMES:
                    raise ValueError
            except (OSError, ValueError):
                self.reply(400)
                return
            with appearance_lock:
                try:
                    if appearance_path is not None:
                        appearance_path.parent.mkdir(parents=True, exist_ok=True)
                        pending = None
                        try:
                            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=appearance_path.parent, delete=False) as file:
                                pending = Path(file.name)
                                json.dump({'theme': value}, file)
                            pending.replace(appearance_path)
                        finally:
                            if pending is not None:
                                pending.unlink(missing_ok=True)
                except OSError:
                    self.json_reply(500, {'error': '无法保存本机主题配色。'})
                    return
                theme = value
            self.json_reply(200, {'theme': value})

        def get_player(self, query):
            status = 200
            try:
                if len(query) > 2048 or re.search(r'%(?![0-9A-Fa-f]{2})', query):
                    raise ValueError
                params = parse_qs(query, keep_blank_values=True, strict_parsing=True, errors='strict', max_num_fields=1)
                term, = params.get('q', [])
                if not player_query(term):
                    raise ValueError
            except ValueError:
                status, result = 400, {'error': '请输入棋手名称或完整的 Riot ID（名称#标签）。'}
            else:
                try:
                    result = search(term.strip()) if search is not None else {'error': '当前未启用本机棋手查询。'}
                    body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
                except Exception:
                    status, result = 500, {'error': '读取本机棋手数据失败，请稍后重试。'}
                else:
                    self.reply(status, body, 'application/json; charset=utf-8')
                    return
            self.reply(status, json.dumps(result, ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8')

        def do_GET(self):

            if not self.trusted_origin():
                self.reply(403)
                return
            path, _, query = self.path.partition('?')
            if self.path in window_paths:
                if self.headers.get('X-TFT-Desk') != '1':
                    self.reply(403)
                    return
                _, window = window_paths[self.path]
                self.json_reply(200, {'native': window is not None, 'pinned': window.pinned if window is not None else False})
            elif path.removeprefix('/api/opgg/') in TOOLS and path.startswith('/api/opgg/') and (self.path == path or (query == 'refresh=1' and opgg_refresh is not None)):
                if self.headers.get('X-TFT-Desk') != '1':
                    self.reply(403)
                    return
                try:
                    result = (opgg_refresh if query else opgg)(path.rsplit('/', 1)[1])
                    body = json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
                except Exception:
                    self.json_reply(503, {'error': '暂时无法读取 OP.GG，请稍后刷新。'})
                else:
                    self.reply(200, body, 'application/json; charset=utf-8')
            elif self.path == '/api/appearance':
                if self.headers.get('X-TFT-Desk') != '1':
                    self.reply(403)
                    return
                self.json_reply(200, {'theme': theme})
            elif path == '/api/player':
                if self.headers.get('X-TFT-Desk') != '1':
                    self.reply(403)
                    return
                self.get_player(query)
            elif self.path in loads:
                if self.headers.get('X-TFT-Desk') != '1':
                    self.reply(403)
                    return
                loader, ttl, lock = loads[self.path]
                with lock:
                    cached, last = cache.get(self.path, (None, 0))
                    if cached is None or monotonic() - last >= ttl:
                        try:
                            data = loader()
                            cached = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
                        except Exception:
                            # Never include diagnostics that might contain game credentials in HTTP output.
                            cached = json.dumps({'connected': False, 'checkedAt': round(time()*1000), 'error': '读取本机数据失败，请稍后刷新。', 'members': []}).encode('utf-8')
                        cache[self.path] = cached, monotonic()
                    body = cached
                self.reply(200, body, 'application/json; charset=utf-8')
            elif self.path in ASSETS:
                name, content = ASSETS[self.path]
                try:
                    self.reply(200, (ROOT/'web'/name).read_bytes(), content)
                except FileNotFoundError:
                    self.reply(404)
            elif re.fullmatch(r'/history-icons/(units|items|traits)/[A-Za-z0-9_-]+\.png', self.path):
                try:
                    root = history_icon_root or (ROOT/'assets/history-icons')
                    asset_root = Path(root).resolve(strict=True)
                    target = (asset_root/path.removeprefix('/history-icons/')).resolve(strict=True)
                    target.relative_to(asset_root)
                    if not target.is_file() or target.suffix.lower() != '.png':
                        raise ValueError
                    self.reply(200, target.read_bytes(), 'image/png')
                except (OSError, RuntimeError, ValueError):
                    self.reply(404)
            elif path == '/favicon.ico':
                self.reply(204)
            else:
                self.reply(404)

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description='TFT Desk — local read-only dashboard')
    parser.add_argument('--port', type=int, default=0, help='local dashboard port; 0 selects a free port')
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--check', action='store_true', help='print a sanitized, one-off live validation')
    args = parser.parse_args()
    names = catalog()
    if args.check:
        data = live(names)
        members = data.get('members', [])
        checks = [{'self': m['isSelf'], 'history': len(m['history']), 'error': m['error'],
                   'latestParticipants': len(m['history'][0]['participants']) if m['history'] else 0,
                   'latestUnits': sum(len(p['units']) for p in m['history'][0]['participants']) if m['history'] else 0,
                   'summary': m['summary'], 'currentQueueSummary': m['summaryQueue']} for m in members]
        if sys.stdout:
            print(json.dumps({'connected': data['connected'], 'error': data.get('error'), 'party': data['party'], 'members': checks}, ensure_ascii=True), flush=True)
        return 0 if data['connected'] and any(m['isSelf'] and not m['error'] for m in members) else 1
    if not 0 <= args.port <= 65535:
        parser.error('invalid port')
    desk = LiveDesk(log_path(), names)
    opgg_names = {k: dict(v) for k, v in names.items()}
    # A separate atlas/catalog leaves the in-game history's lookup unchanged.
    opgg_names['portraits'] = {}
    try:
        extra = json.loads((ROOT/'assets/opgg.zh.json').read_text(encoding='utf-8'))
        for k in ('units', 'items', 'traits', 'portraits'):
            opgg_names.setdefault(k, {}).update(extra.get(k, {}))
    except (OSError, ValueError):
        pass
    meta = PublicMeta(opgg_names)
    from contextlib import ExitStack
    config_dir = Path(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CONFIG_HOME') or Path.home()/'.config') / 'TFTDesk'
    with ExitStack() as stack:
        companion = mini = None
        if not args.no_browser and sys.platform == 'win32':
            subdir = stack.enter_context(tempfile.TemporaryDirectory(prefix='tftdesk-opgg-', ignore_cleanup_errors=True))
            companion = Companion(Path(subdir))
            stack.callback(companion.close)
            mini_dir = stack.enter_context(tempfile.TemporaryDirectory(prefix='tftdesk-mini-', ignore_cleanup_errors=True))
            mini = Companion(Path(mini_dir), title='弈册 - Mini')
            stack.callback(mini.close)
        server = stack.enter_context(server_for(args.port, desk.snapshot, names=names, room=desk.room,
                    reload=lambda: desk.snapshot(force=True), search=desk.search,
                    appearance_path=config_dir/'appearance.json', opgg=meta.get,
                    opgg_refresh=lambda kind: meta.get(kind, force=True), companion=companion, mini=mini))
        url = f'http://127.0.0.1:{server.server_port}/'
        if sys.stdout:
            print(f'TFT Desk: {url}', flush=True)
        if args.no_browser or sys.platform != 'win32':
            if not args.no_browser:
                threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        else:
            # Separate temporary profile, so Chromium does not reuse a regular browser window.
            with tempfile.TemporaryDirectory(prefix='tftdesk-app-', ignore_cleanup_errors=True) as profile:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                window = launch_window(url, Path(profile))
                if not window:
                    server.shutdown()
                    thread.join()
                    import ctypes
                    ctypes.windll.user32.MessageBoxW(0, '未找到可用的 Microsoft Edge 或 Google Chrome。', '弈册', 16)
                    return 1
                try:
                    window.wait()
                finally:
                    server.shutdown()
                    thread.join()
    return 0


if __name__ == '__main__':
    sys.exit(main())
