import contextlib
import ctypes
import re
import sys
from ctypes import POINTER
from ctypes import byref
from ctypes import c_float
from ctypes import c_int
from ctypes import c_void_p
from ctypes import wintypes

assert sys.platform == "win32"

CLSID_ENUMERATOR = "{BCDE0395-E52F-467C-8E3D-C4579291692E}"
IID_ENUMERATOR = "{A95664D2-9614-4F35-A746-DE8DB63617E6}"
IID_MANAGER2 = "{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}"
IID_CONTROL2 = "{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}"
IID_SIMPLE_VOLUME = "{87CE5498-68D6-44E5-9215-6DA47EF883D8}"
CLSCTX_ALL = 0x17
E_RENDER = 0
DEVICE_ACTIVE = 1
QUERY_LIMITED = 0x1000

ole32 = ctypes.OleDLL("ole32")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class Guid(ctypes.Structure):
    _fields_ = [
        ("data1", wintypes.DWORD),
        ("data2", wintypes.WORD),
        ("data3", wintypes.WORD),
        ("data4", ctypes.c_ubyte * 8),
    ]


def guid(text):
    out = Guid()
    ole32.CLSIDFromString(ctypes.c_wchar_p(text), byref(out))
    return out


def method(ptr, index, *argtypes):
    table = ctypes.cast(ptr, POINTER(POINTER(c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *argtypes)
    fn = proto(table[index])
    return lambda *args: fn(ptr, *args)


def release(ptr):
    if ptr:
        table = ctypes.cast(ptr, POINTER(POINTER(c_void_p)))[0]
        ctypes.WINFUNCTYPE(wintypes.ULONG, c_void_p)(table[2])(ptr)


def init_com():
    with contextlib.suppress(OSError):
        ole32.CoInitializeEx(None, 0)


def process_name(pid):
    handle = kernel32.OpenProcess(QUERY_LIMITED, False, pid)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, byref(size)):
            return ""
        return buf.value.replace("/", "\\").split("\\")[-1]
    finally:
        kernel32.CloseHandle(handle)


def app_matches(app_id, exe):
    app_id, exe = app_id.lower(), exe.lower()
    if not app_id or not exe:
        return False
    if app_id.endswith(".exe"):
        return app_id.replace("/", "\\").split("\\")[-1] == exe
    stem = exe.removesuffix(".exe")
    return len(stem) >= 3 and stem in re.sub(r"[^a-z0-9]", "", app_id)


def audio_sessions():
    init_com()
    out = []
    enumerator = c_void_p()
    devices = c_void_p()
    try:
        ole32.CoCreateInstance(
            byref(guid(CLSID_ENUMERATOR)),
            None,
            CLSCTX_ALL,
            byref(guid(IID_ENUMERATOR)),
            byref(enumerator),
        )
        method(enumerator, 3, c_int, wintypes.DWORD, POINTER(c_void_p))(
            E_RENDER, DEVICE_ACTIVE, byref(devices)
        )
        count = wintypes.UINT()
        method(devices, 3, POINTER(wintypes.UINT))(byref(count))
        for i in range(count.value):
            device = c_void_p()
            try:
                method(devices, 4, wintypes.UINT, POINTER(c_void_p))(
                    i, byref(device)
                )
                out.extend(device_sessions(device))
            except OSError:
                pass
            finally:
                release(device)
    finally:
        release(devices)
        release(enumerator)
    return out


def device_sessions(device):
    out = []
    manager = c_void_p()
    sessions = c_void_p()
    try:
        method(device, 3, POINTER(Guid), wintypes.DWORD, c_void_p, c_void_p)(
            byref(guid(IID_MANAGER2)), CLSCTX_ALL, None, byref(manager)
        )
        method(manager, 5, POINTER(c_void_p))(byref(sessions))
        count = c_int()
        method(sessions, 3, POINTER(c_int))(byref(count))
        for i in range(count.value):
            control = c_void_p()
            method(sessions, 4, c_int, POINTER(c_void_p))(i, byref(control))
            control2 = c_void_p()
            try:
                method(control, 0, POINTER(Guid), POINTER(c_void_p))(
                    byref(guid(IID_CONTROL2)), byref(control2)
                )
                pid = wintypes.DWORD()
                method(control2, 14, POINTER(wintypes.DWORD))(byref(pid))
                volume = c_void_p()
                method(control, 0, POINTER(Guid), POINTER(c_void_p))(
                    byref(guid(IID_SIMPLE_VOLUME)), byref(volume)
                )
                if pid.value:
                    out.append((process_name(pid.value), volume))
                else:
                    release(volume)
            except OSError:
                pass
            finally:
                release(control2)
                release(control)
    finally:
        release(sessions)
        release(manager)
    return out


def _with_volumes(app_id, action):
    sessions = audio_sessions()
    try:
        found = [v for exe, v in sessions if app_matches(app_id, exe)]
        return action(found) if found else None
    finally:
        for _exe, v in sessions:
            release(v)


def get_volume(app_id):
    def read(found):
        level = c_float()
        method(found[0], 4, POINTER(c_float))(byref(level))
        return round(float(level.value), 3)

    return _with_volumes(app_id, read)


def set_volume(app_id, value):
    value = max(0.0, min(1.0, float(value)))

    def write(found):
        for v in found:
            method(v, 3, c_float, c_void_p)(value, None)
        return value

    return _with_volumes(app_id, write)
