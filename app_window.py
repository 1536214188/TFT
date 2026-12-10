"""Use a dedicated Chromium app window instead of a tab in the regular browser."""
import os
import re
import subprocess
import threading
from pathlib import Path


def chromium_candidates():
    paths = ('Microsoft/Edge/Application/msedge.exe', 'Google/Chrome/Application/chrome.exe')
    for name in paths:
        for env in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
            if root := os.environ.get(env):
                yield Path(root).resolve() / name


def browser_command(browser, url, profile):
    match = re.fullmatch(r'http://127\.0\.0\.1:([0-9]{1,5})/(opgg|mini)?', url)
    if not match or not 0 < int(match[1]) <= 65535:
        raise ValueError('Only a local dashboard URL is supported')
    if browser.name.lower() not in {'msedge.exe', 'chrome.exe'} or not browser.is_absolute():
        raise ValueError('Unsupported browser path')
    return [str(browser), f'--app={url}', f'--user-data-dir={profile}', '--no-first-run',
            '--no-default-browser-check', '--disable-background-mode', '--no-proxy-server',
            '--disable-sync', '--window-size=' + {None:'1160,820', 'opgg':'516,689', 'mini':'340,420'}[match[2]]]


def launch_window(url, profile):
    for browser in chromium_candidates():
        if browser.is_file():
            try:
                return subprocess.Popen(browser_command(browser, url, profile),
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
            except OSError:
                pass
    return None


class Companion:
    """Own just one Chromium app process with its own profile and HWND."""
    def __init__(self, profile, title='TFT Desk - OP.GG'):
        self.profile = profile
        self.title = title
        self.process = None
        self.pinned = False
        self.lock = threading.Lock()

    def _hwnd(self):
        import ctypes as c
        from ctypes import wintypes as w
        if not self.process or self.process.poll() is not None:
            return None
        u = c.windll.user32
        proc_id = u.GetWindowThreadProcessId
        proc_id.argtypes = (w.HWND, c.POINTER(w.DWORD))
        get_title = u.GetWindowTextW
        get_title.argtypes = (w.HWND, w.LPWSTR, c.c_int)
        result = []
        callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

        @callback
        def visit(hwnd, _):
            pid = w.DWORD()
            proc_id(hwnd, c.byref(pid))
            if pid.value == self.process.pid:
                title = c.create_unicode_buffer(256)
                get_title(hwnd, title, len(title))
                if self.title in title.value:
                    result.append(hwnd)
                    return False
            return True

        u.EnumWindows(visit, 0)
        return result[0] if result else None

    def open(self, url):
        with self.lock:
            if self.process and self.process.poll() is None:
                if hwnd := self._hwnd():
                    import ctypes as c
                    from ctypes import wintypes as w
                    u = c.windll.user32
                    if u.IsIconic(w.HWND(hwnd)):
                        u.ShowWindow(w.HWND(hwnd), 9)
                    u.SetForegroundWindow(w.HWND(hwnd))
                return
            self.pinned = False
            self.process = launch_window(url, self.profile)
            if not self.process:
                raise OSError('Unable to start companion')

    def toggle_pin(self):
        import ctypes as c
        from ctypes import wintypes as w
        with self.lock:
            hwnd = self._hwnd()
            if not hwnd or not c.windll.user32.SetWindowPos(w.HWND(hwnd), w.HWND(-2 if self.pinned else -1),
                                                           0, 0, 0, 0, 0x0013):
                raise OSError('Unable to pin companion')
            self.pinned = not self.pinned
            return self.pinned

    def close(self):
        with self.lock:
            if not self.process or self.process.poll() is not None:
                return
            if hwnd := self._hwnd():
                import ctypes as c
                from ctypes import wintypes as w
                c.windll.user32.PostMessageW(w.HWND(hwnd), 0x10, 0, 0)
                try:
                    self.process.wait(timeout=4)
                    return
                except subprocess.TimeoutExpired:
                    pass
            self.process.terminate()
            self.process.wait(timeout=4)
