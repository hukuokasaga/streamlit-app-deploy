"""Input backends.

`KeyboardBackend`  - real keyboard/mouse input via SendInput (Windows only).
`PadBackend`       - a virtual Xbox 360 pad via vgamepad + ViGEmBus.  EDF6 is a
                     console port, so pad input is often the most reliable way in.
`DryRunBackend`    - sends nothing, just logs.  Use it to rehearse a config.
"""

from __future__ import annotations

import time
from typing import Callable

from . import win_input


class Backend:
    name = "base"
    supports_keys = False
    supports_pad = False

    def key_down(self, key: str) -> None: raise NotImplementedError
    def key_up(self, key: str) -> None: raise NotImplementedError
    def mouse_down(self, button: str) -> None: raise NotImplementedError
    def mouse_up(self, button: str) -> None: raise NotImplementedError
    def move(self, dx: int, dy: int, duration: float = 0.0) -> None: raise NotImplementedError
    def wheel(self, delta: int) -> None: raise NotImplementedError
    def button_down(self, button: str) -> None: raise NotImplementedError
    def button_up(self, button: str) -> None: raise NotImplementedError
    def stick(self, which: str, x: float, y: float) -> None: raise NotImplementedError
    def trigger(self, which: str, value: float) -> None: raise NotImplementedError
    def release_all(self) -> None: pass


class KeyboardBackend(Backend):
    name = "keyboard"
    supports_keys = True

    def key_down(self, key): win_input.key_down(key)
    def key_up(self, key): win_input.key_up(key)
    def mouse_down(self, button): win_input.mouse_down(button)
    def mouse_up(self, button): win_input.mouse_up(button)
    def move(self, dx, dy, duration=0.0): win_input.move_relative(dx, dy, duration)
    def wheel(self, delta): win_input.wheel(delta)
    def release_all(self): win_input.release_all()


PAD_BUTTONS = {
    "a": "XUSB_GAMEPAD_A", "b": "XUSB_GAMEPAD_B", "x": "XUSB_GAMEPAD_X", "y": "XUSB_GAMEPAD_Y",
    "lb": "XUSB_GAMEPAD_LEFT_SHOULDER", "rb": "XUSB_GAMEPAD_RIGHT_SHOULDER",
    "start": "XUSB_GAMEPAD_START", "back": "XUSB_GAMEPAD_BACK",
    "ls": "XUSB_GAMEPAD_LEFT_THUMB", "rs": "XUSB_GAMEPAD_RIGHT_THUMB",
    "up": "XUSB_GAMEPAD_DPAD_UP", "down": "XUSB_GAMEPAD_DPAD_DOWN",
    "left": "XUSB_GAMEPAD_DPAD_LEFT", "right": "XUSB_GAMEPAD_DPAD_RIGHT",
}


class PadBackend(Backend):
    """Virtual Xbox pad.  Needs `pip install vgamepad` plus the ViGEmBus driver."""

    name = "pad"
    supports_pad = True

    def __init__(self):
        try:
            import vgamepad as vg
        except ImportError as exc:  # pragma: no cover - depends on local install
            raise RuntimeError(
                "pad バックエンドには vgamepad と ViGEmBus ドライバが必要です:\n"
                "  pip install vgamepad   (インストール時に ViGEmBus も入ります)"
            ) from exc
        self._vg = vg
        self._pad = vg.VX360Gamepad()
        self._down: set[str] = set()

    def _resolve(self, button: str):
        key = button.strip().lower()
        if key not in PAD_BUTTONS:
            raise ValueError(f"未知のパッドボタン: {button!r} (使える: {', '.join(sorted(PAD_BUTTONS))})")
        return getattr(self._vg.XUSB_BUTTON, PAD_BUTTONS[key])

    def button_down(self, button):
        self._pad.press_button(button=self._resolve(button))
        self._pad.update()
        self._down.add(button.strip().lower())

    def button_up(self, button):
        self._pad.release_button(button=self._resolve(button))
        self._pad.update()
        self._down.discard(button.strip().lower())

    def stick(self, which, x, y):
        clamp = lambda v: max(-1.0, min(1.0, float(v)))
        if which.strip().lower() in ("left", "l", "ls"):
            self._pad.left_joystick_float(x_value_float=clamp(x), y_value_float=clamp(y))
        else:
            self._pad.right_joystick_float(x_value_float=clamp(x), y_value_float=clamp(y))
        self._pad.update()

    def trigger(self, which, value):
        value = max(0.0, min(1.0, float(value)))
        if which.strip().lower() in ("left", "l", "lt"):
            self._pad.left_trigger_float(value_float=value)
        else:
            self._pad.right_trigger_float(value_float=value)
        self._pad.update()

    def release_all(self):
        try:
            self._pad.reset()
            self._pad.update()
        except Exception:
            pass
        self._down.clear()


def _check_pad(button: str) -> str:
    if button.strip().lower() not in PAD_BUTTONS:
        raise ValueError(f"未知のパッドボタン: {button!r} (使える: {', '.join(sorted(PAD_BUTTONS))})")
    return button


class DryRunBackend(Backend):
    """Logs what would be sent.  Works on any OS - handy for testing a config."""

    name = "dry-run"
    supports_keys = True
    supports_pad = True

    def __init__(self, log: Callable[[str], None] = print):
        self._log = log

    def _emit(self, text: str) -> None:
        self._log(f"[dry-run] {text}")

    def key_down(self, key): self._emit(f"key down  {win_input.validate_key(key)}")
    def key_up(self, key): self._emit(f"key up    {win_input.validate_key(key)}")
    def mouse_down(self, button): self._emit(f"mouse down {win_input.validate_button(button)}")
    def mouse_up(self, button): self._emit(f"mouse up   {win_input.validate_button(button)}")
    def move(self, dx, dy, duration=0.0):
        self._emit(f"mouse move dx={dx} dy={dy} ({duration:.2f}s)")
        if duration:
            time.sleep(min(duration, 0.2))
    def wheel(self, delta): self._emit(f"wheel {delta}")
    def button_down(self, button): self._emit(f"pad down  {_check_pad(button)}")
    def button_up(self, button): self._emit(f"pad up    {_check_pad(button)}")
    def stick(self, which, x, y): self._emit(f"stick {which} x={x} y={y}")
    def trigger(self, which, value): self._emit(f"trigger {which} {value}")
    def release_all(self): self._emit("release all")


def make_backend(name: str, log: Callable[[str], None] = print) -> Backend:
    name = (name or "keyboard").strip().lower()
    if name in ("dry", "dry-run", "dryrun", "none"):
        return DryRunBackend(log)
    if name in ("pad", "gamepad", "xinput"):
        return PadBackend()
    if name in ("keyboard", "kb", "key", "mouse"):
        if not win_input.IS_WINDOWS:
            raise RuntimeError(
                "keyboard バックエンドは Windows 専用です。"
                "他のOSで動作確認するなら backend を 'dry' にしてください。"
            )
        return KeyboardBackend()
    raise ValueError(f"未知の backend: {name!r} (keyboard / pad / dry)")
