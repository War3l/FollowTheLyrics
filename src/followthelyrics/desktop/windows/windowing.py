import ctypes
import logging
import sys
from ctypes import wintypes

from followthelyrics.desktop.windows import api

assert sys.platform == "win32"

logger = logging.getLogger(__name__)

HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_NOOWNERZORDER = 0x0200
GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x20
WS_EX_TOOLWINDOW = 0x80
WS_EX_NOACTIVATE = 0x08000000
EVENT_SYSTEM_FOREGROUND = 3
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWCP_ROUND = 2
DWMSBT_TRANSIENTWINDOW = 3
BACKDROP_MIN_BUILD = 22621
SWP_NOZORDER = 0x0004
GWL_STYLE = -16
WS_SYSMENU = 0x00080000
WTA_NONCLIENT = 1
WTNCA_HIDE = 0x1 | 0x2 | 0x4
DWMWA_COLOR_NONE = 0xFFFFFFFE
SWP_FRAMECHANGED = 0x0020
WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
SM_CYSIZEFRAME = 33
SM_CXPADDEDBORDER = 92
HIT_CODES = {
    "caption": 2,
    "left": 10,
    "right": 11,
    "top": 12,
    "topleft": 13,
    "topright": 14,
    "bottom": 15,
    "bottomleft": 16,
    "bottomright": 17,
}


class ThemeOptions(ctypes.Structure):
    _fields_ = (("flags", wintypes.DWORD), ("mask", wintypes.DWORD))


class Margins(ctypes.Structure):
    _fields_ = (
        ("left", ctypes.c_int),
        ("right", ctypes.c_int),
        ("top", ctypes.c_int),
        ("bottom", ctypes.c_int),
    )


def _set_attribute(window, attribute, value):
    return ctypes.windll.dwmapi.DwmSetWindowAttribute(
        ctypes.c_void_p(int(window)),
        attribute,
        ctypes.byref(value),
        ctypes.sizeof(value),
    )


def _bgr(color):
    rgb = int(color.lstrip("#"), 16)
    red, green, blue = rgb >> 16, (rgb >> 8) & 0xFF, rgb & 0xFF
    return (blue << 16) | (green << 8) | red


_frame_dll = None


def _frame_api():
    global _frame_dll
    if _frame_dll is None:
        dll = ctypes.WinDLL("user32")
        dll.SetWindowPos.argtypes = (
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        )
        dll.IsZoomed.argtypes = (wintypes.HWND,)
        dll.GetDpiForWindow.argtypes = (wintypes.HWND,)
        dll.GetDpiForWindow.restype = wintypes.UINT
        dll.GetSystemMetricsForDpi.argtypes = (ctypes.c_int, wintypes.UINT)
        dll.DefWindowProcW.argtypes = (
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )
        dll.DefWindowProcW.restype = wintypes.LPARAM
        _frame_dll = dll
    return _frame_dll


class ForegroundHook:
    def __init__(self, callback):
        self._proc = api.WinEventProc(lambda *_: callback())
        self._handle = api.user32().SetWinEventHook(
            EVENT_SYSTEM_FOREGROUND,
            EVENT_SYSTEM_FOREGROUND,
            None,
            self._proc,
            0,
            0,
            0,
        )

    def close(self):
        if not self._handle:
            return
        try:
            api.user32().UnhookWinEvent(self._handle)
        except OSError:
            logger.debug("close failed", exc_info=True)
        self._handle = None


class NoHook:
    def close(self):
        pass


class DwmWindowing:
    def prepare_overlay(self, window):
        try:
            user32 = api.user32()
            style = user32.GetWindowLongPtrW(window, GWL_EXSTYLE)
            user32.SetWindowLongPtrW(
                window,
                GWL_EXSTYLE,
                style | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            )
        except Exception:
            logger.debug("prepare_overlay failed", exc_info=True)

    def place_overlay(self, window, x, y, width, height):
        pass

    def raise_overlay(self, window):
        try:
            api.user32().SetWindowPos(
                window,
                wintypes.HWND(HWND_TOPMOST),
                0,
                0,
                0,
                0,
                SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER,
            )
        except Exception:
            logger.debug("raise_overlay failed", exc_info=True)

    def on_foreground_change(self, callback):
        try:
            return ForegroundHook(callback)
        except Exception:
            logger.debug("on_foreground_change failed", exc_info=True)
            return NoHook()

    def supports_backdrop(self):
        return sys.getwindowsversion().build >= BACKDROP_MIN_BUILD

    def enable_backdrop(self, window):
        if not self.supports_backdrop():
            return False
        try:
            margins = Margins(-1, -1, -1, -1)
            ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(
                ctypes.c_void_p(int(window)), ctypes.byref(margins)
            )
            kind = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
            return _set_attribute(window, DWMWA_SYSTEMBACKDROP_TYPE, kind) == 0
        except Exception:
            logger.debug("enable_backdrop failed", exc_info=True)
            return False

    def dark_title_bar(self, window):
        try:
            _set_attribute(
                window, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.c_int(1)
            )
        except Exception:
            logger.debug("dark_title_bar failed", exc_info=True)

    def round_corners(self, window):
        try:
            _set_attribute(
                window,
                DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.c_int(DWMWCP_ROUND),
            )
        except Exception:
            logger.debug("round_corners failed", exc_info=True)

    def custom_frame(self):
        return True

    def prepare_frame(self, window):
        try:
            user32 = api.user32()
            style = user32.GetWindowLongPtrW(window, GWL_STYLE)
            user32.SetWindowLongPtrW(window, GWL_STYLE, style & ~WS_SYSMENU)
            _frame_api().SetWindowPos(
                window,
                None,
                0,
                0,
                0,
                0,
                SWP_NOMOVE
                | SWP_NOSIZE
                | SWP_NOZORDER
                | SWP_NOACTIVATE
                | SWP_FRAMECHANGED,
            )
            options = ThemeOptions(WTNCA_HIDE, WTNCA_HIDE)
            ctypes.windll.uxtheme.SetWindowThemeAttribute(
                ctypes.c_void_p(int(window)),
                WTA_NONCLIENT,
                ctypes.byref(options),
                ctypes.sizeof(options),
            )
            _set_attribute(
                window, DWMWA_CAPTION_COLOR, ctypes.c_uint(DWMWA_COLOR_NONE)
            )
        except Exception:
            logger.debug("prepare_frame failed", exc_info=True)
        self.round_corners(window)

    def frame_message(self, kind, message, hit_test):
        if kind != b"windows_generic_MSG":
            return None
        msg = wintypes.MSG.from_address(message)
        if msg.message == WM_NCCALCSIZE and msg.wParam:
            user32 = _frame_api()
            rect = wintypes.RECT.from_address(msg.lParam)
            top = rect.top
            user32.DefWindowProcW(msg.hWnd, msg.message, msg.wParam, msg.lParam)
            rect.top = top
            if user32.IsZoomed(msg.hWnd):
                dpi = user32.GetDpiForWindow(msg.hWnd)
                rect.top += user32.GetSystemMetricsForDpi(
                    SM_CYSIZEFRAME, dpi
                ) + user32.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi)
            return 0
        if msg.message == WM_NCHITTEST:
            code = HIT_CODES.get(hit_test() or "")
            if code is None:
                return None
            return code
        return None

    def color_title_bar(self, window, colors):
        try:
            for attribute, color in (
                (DWMWA_CAPTION_COLOR, colors.caption),
                (DWMWA_BORDER_COLOR, colors.border),
                (DWMWA_TEXT_COLOR, colors.text),
            ):
                _set_attribute(window, attribute, ctypes.c_uint(_bgr(color)))
        except Exception:
            logger.debug("color_title_bar failed", exc_info=True)
