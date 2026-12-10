"""Read startup arguments for the standalone TFT client using limited query access."""
import ctypes as ct
from ctypes import wintypes as wt
import os

CLIENT_IMAGE = 'TFTTencentClient.exe'


class ProcessEntry(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('usage', wt.DWORD), ('pid', wt.DWORD),
                ('heap', ct.c_size_t), ('module', wt.DWORD), ('threads', wt.DWORD),
                ('parent', wt.DWORD), ('priority', wt.LONG), ('flags', wt.DWORD),
                ('image', wt.WCHAR * 260)]


class UnicodeString(ct.Structure):
    _fields_ = [('length', wt.USHORT), ('max_length', wt.USHORT), ('text', ct.c_void_p)]


def _bind(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.restype, fn.argtypes = result, args
    return fn


def _client_pids(kernel, close):
    session_of = _bind(kernel, 'ProcessIdToSessionId', wt.BOOL, wt.DWORD, ct.POINTER(wt.DWORD))
    current = wt.DWORD()
    if not session_of(os.getpid(), ct.byref(current)):
        raise ct.WinError(ct.get_last_error())
    snapshot = _bind(kernel, 'CreateToolhelp32Snapshot', wt.HANDLE, wt.DWORD, wt.DWORD)(0x00000002, 0)
    if snapshot == ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    entry = ProcessEntry()
    entry.size = ct.sizeof(entry)
    out = []
    try:
        first = _bind(kernel, 'Process32FirstW', wt.BOOL, wt.HANDLE, ct.POINTER(ProcessEntry))
        advance = _bind(kernel, 'Process32NextW', wt.BOOL, wt.HANDLE, ct.POINTER(ProcessEntry))
        valid = first(snapshot, ct.byref(entry))
        while valid:
            if entry.image.casefold() == CLIENT_IMAGE.casefold():
                target = wt.DWORD()
                if session_of(entry.pid, ct.byref(target)) and target.value == current.value:
                    out.append(entry.pid)
            valid = advance(snapshot, ct.byref(entry))
        return out
    finally:
        close(snapshot)


def read_client_commands():
    """Yield commands in the current Windows session; None means unreadable."""
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    close = _bind(kernel, 'CloseHandle', wt.BOOL, wt.HANDLE)
    open_process = _bind(kernel, 'OpenProcess', wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
    query = _bind(ct.WinDLL('ntdll'), 'NtQueryInformationProcess', wt.LONG,
                  wt.HANDLE, wt.ULONG, ct.c_void_p, wt.ULONG, ct.POINTER(wt.ULONG))
    for pid in _client_pids(kernel, close):
        handle = open_process(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        command = None
        if handle:
            try:
                command = _query_command(query, handle)
            finally:
                close(handle)
        yield command


def _query_command(query, handle):
    # ProcessCommandLineInformation returns a counted string in our own buffer.
    # No remote memory read, admin relaunch, or credentials written to disk.
    needed = wt.ULONG()
    status = query(handle, 60, None, 0, ct.byref(needed)) & 0xffffffff
    if status not in (0xc0000004, 0xc0000023, 0x80000005) or not ct.sizeof(UnicodeString) <= needed.value <= 128*1024:
        return None
    buf = ct.create_string_buffer(needed.value)
    if query(handle, 60, buf, len(buf), ct.byref(needed)) != 0:
        return None
    value = UnicodeString.from_buffer(buf)
    begin = ct.addressof(buf)
    if (not value.text or not value.length or value.length % 2 or
            not begin + ct.sizeof(UnicodeString) <= value.text <= value.text + value.length <= begin + len(buf)):
        return None
    return ct.string_at(value.text, value.length).decode('utf-16-le', errors='replace')
