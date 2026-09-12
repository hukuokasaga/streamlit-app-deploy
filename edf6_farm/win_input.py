"""Windows input injection using SendInput with DirectInput-compatible scancodes.

EDF6, like most DirectX titles, reads raw scancodes and ignores the virtual-key
events that high-level automation libraries post.  Everything here is therefore
sent as a scancode (KEYEVENTF_SCANCODE), and mouse look is sent as a *relative*
move so that games using raw mouse input react to it.

Importing this module is safe on any OS: the Windows API is only touched when a
function is actually called.
"""

from __future__ import annotations

import ctypes
import sys
import time

IS_WINDOWS = sys.platform == "win32"

# --- SendInput plumbing ------------------------------------------------------

ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800


class _KeyBdInput(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _HardwareInput(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_ulong),
        ("wParamL", ctypes.c_ushort),
        ("wParamH", ctypes.c_ushort),
    ]


class _InputUnion(ctypes.Union):
    _fields_ = [("ki", _KeyBdInput), ("mi", _MouseInput), ("hi", _HardwareInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _InputUnion)]


# Scancode set 1.  Values above 0x80 are the extended-key block: they are sent as
# (code & 0x7F) together with KEYEVENTF_EXTENDEDKEY.
SCANCODES = {
    "esc": 0x01, "1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06,
    "6": 0x07, "7": 0x08, "8": 0x09, "9": 0x0A, "0": 0x0B, "-": 0x0C,
    "=": 0x0D, "backspace": 0x0E, "tab": 0x0F,
    "q": 0x10, "w": 0x11, "e": 0x12, "r": 0x13, "t": 0x14, "y": 0x15,
    "u": 0x16, "i": 0x17, "o": 0x18, "p": 0x19, "[": 0x1A, "]": 0x1B,
    "enter": 0x1C, "ctrl": 0x1D, "lctrl": 0x1D,
    "a": 0x1E, "s": 0x1F, "d": 0x20, "f": 0x21, "g": 0x22, "h": 0x23,
    "j": 0x24, "k": 0x25, "l": 0x26, ";": 0x27, "'": 0x28, "`": 0x29,
    "shift": 0x2A, "lshift": 0x2A, "\\": 0x2B,
    "z": 0x2C, "x": 0x2D, "c": 0x2E, "v": 0x2F, "b": 0x30, "n": 0x31,
    "m": 0x32, ",": 0x33, ".": 0x34, "/": 0x35, "rshift": 0x36,
    "alt": 0x38, "lalt": 0x38, "space": 0x39, "capslock": 0x3A,
    "f1": 0x3B, "f2": 0x3C, "f3": 0x3D, "f4": 0x3E, "f5": 0x3F, "f6": 0x40,
    "f7": 0x41, "f8": 0x42, "f9": 0x43, "f10": 0x44, "f11": 0x57, "f12": 0x58,
    "numpad0": 0x52, "numpad1": 0x4F, "numpad2": 0x50, "numpad3": 0x51,
    "numpad4": 0x4B, "numpad5": 0x4C, "numpad6": 0x4D, "numpad7": 0x47,
    "numpad8": 0x48, "numpad9": 0x49,
    # extended block
    "numpadenter": 0x9C, "rctrl": 0x9D, "ralt": 0xB8,
    "home": 0xC7, "up": 0xC8, "pageup": 0xC9, "left": 0xCB, "right": 0xCD,
    "end": 0xCF, "down": 0xD0, "pagedown": 0xD1, "insert": 0xD2, "delete": 0xD3,
}

# Virtual-key codes, used only for reading hotkey state (GetAsyncKeyState).
VK_CODES = {
    "esc": 0x1B, "space": 0x20, "enter": 0x0D, "tab": 0x09, "backspace": 0x08,
    "shift": 0x10, "ctrl": 0x11, "alt": 0x12, "capslock": 0x14,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "pause": 0x13, "scrolllock": 0x91,
}
VK_CODES.update({str(d): 0x30 + d for d in range(10)})
VK_CODES.update({chr(c): c for c in range(ord("A"), ord("Z") + 1)})
VK_CODES.update({chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)})
VK_CODES.update({f"f{n}": 0x6F + n for n in range(1, 25)})  # F1=0x70 .. F24=0x87


class InputError(RuntimeError):
    pass


def _user32():
    if not IS_WINDOWS:
        raise InputError(
            "キー入力の送信は Windows でのみ動作します "
            "(このモジュールは win32 以外では使えません)。--dry-run を使ってください。"
        )
    return ctypes.windll.user32


def _send(*inputs: _Input) -> None:
    n = len(inputs)
    arr = (_Input * n)(*inputs)
    sent = _user32().SendInput(n, ctypes.byref(arr), ctypes.sizeof(_Input))
    if sent != n:
        raise InputError(f"SendInput failed (sent {sent}/{n}); ゲームが管理者権限で動いていませんか?")


def _scancode(key: str) -> int:
    code = SCANCODES.get(key.strip().lower())
    if code is None:
        raise InputError(f"未知のキー名: {key!r} (使えるキー: {', '.join(sorted(SCANCODES))})")
    return code


def _key_input(key: str, up: bool) -> _Input:
    code = _scancode(key)
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if up else 0)
    if code > 0x80:
        flags |= KEYEVENTF_EXTENDEDKEY
        code &= 0x7F
    return _Input(type=INPUT_KEYBOARD, u=_InputUnion(ki=_KeyBdInput(0, code, flags, 0, 0)))


# --- public API --------------------------------------------------------------

_held_keys: set[str] = set()
_held_buttons: set[str] = set()

_BUTTON_FLAGS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


def validate_key(key: str) -> str:
    """Raise InputError unless `key` is a key name we can actually send."""
    _scancode(key)
    return key


def validate_button(button: str) -> str:
    if button not in _BUTTON_FLAGS:
        raise InputError(
            f"未知のマウスボタン: {button!r} (使える: {', '.join(sorted(_BUTTON_FLAGS))})"
        )
    return button


def key_down(key: str) -> None:
    _send(_key_input(key, up=False))
    _held_keys.add(key.lower())


def key_up(key: str) -> None:
    _send(_key_input(key, up=True))
    _held_keys.discard(key.lower())


def tap(key: str, hold: float = 0.05) -> None:
    key_down(key)
    time.sleep(max(hold, 0.01))
    key_up(key)


def mouse_down(button: str = "left") -> None:
    down, _ = _BUTTON_FLAGS[validate_button(button)]
    _send(_Input(type=INPUT_MOUSE, u=_InputUnion(mi=_MouseInput(0, 0, 0, down, 0, 0))))
    _held_buttons.add(button)


def mouse_up(button: str = "left") -> None:
    _, up = _BUTTON_FLAGS[validate_button(button)]
    _send(_Input(type=INPUT_MOUSE, u=_InputUnion(mi=_MouseInput(0, 0, 0, up, 0, 0))))
    _held_buttons.discard(button)


def click(button: str = "left", hold: float = 0.05) -> None:
    mouse_down(button)
    time.sleep(max(hold, 0.01))
    mouse_up(button)


def move_relative(dx: int, dy: int, duration: float = 0.0, steps: int = 0) -> None:
    """Relative mouse move, i.e. a camera turn.  Split into small steps so the
    game's mouse smoothing follows it instead of discarding one huge jump."""
    if duration <= 0 and steps <= 0:
        _send(_Input(type=INPUT_MOUSE,
                     u=_InputUnion(mi=_MouseInput(int(dx), int(dy), 0, MOUSEEVENTF_MOVE, 0, 0))))
        return
    steps = steps or max(1, int(duration / 0.01))
    per_x, per_y = dx / steps, dy / steps
    acc_x = acc_y = 0.0
    for i in range(steps):
        acc_x += per_x
        acc_y += per_y
        step_x, step_y = int(acc_x), int(acc_y)
        acc_x -= step_x
        acc_y -= step_y
        if step_x or step_y:
            _send(_Input(type=INPUT_MOUSE,
                         u=_InputUnion(mi=_MouseInput(step_x, step_y, 0, MOUSEEVENTF_MOVE, 0, 0))))
        if duration > 0:
            time.sleep(duration / steps)


def wheel(delta: int) -> None:
    _send(_Input(type=INPUT_MOUSE,
                 u=_InputUnion(mi=_MouseInput(0, 0, int(delta), MOUSEEVENTF_WHEEL, 0, 0))))


def release_all() -> None:
    """Panic release.  Never raises - it runs on the emergency-stop path."""
    for key in list(_held_keys):
        try:
            key_up(key)
        except Exception:
            _held_keys.discard(key)
    for button in list(_held_buttons):
        try:
            mouse_up(button)
        except Exception:
            _held_buttons.discard(button)


def held() -> tuple[list[str], list[str]]:
    return sorted(_held_keys), sorted(_held_buttons)


# --- window / hotkey helpers -------------------------------------------------

def is_key_pressed(key: str) -> bool:
    """True while the physical key is down.  Used for the emergency-stop hotkey,
    so it must work even when the game owns the foreground window."""
    if not IS_WINDOWS:
        return False
    vk = VK_CODES.get(key.strip().lower())
    if vk is None:
        raise InputError(f"ホットキーに使えないキー名: {key!r}")
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def foreground_window_title() -> str:
    if not IS_WINDOWS:
        return ""
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def screen_size() -> tuple[int, int]:
    if not IS_WINDOWS:
        return (0, 0)
    user32 = ctypes.windll.user32
    return (user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
