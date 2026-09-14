"""The macro engine: reads a JSON config and runs its step list in a loop.

Safety rules that are always on, because an input macro that keeps typing into
the wrong window is the thing that actually causes damage:

* the emergency-stop hotkey (default F12) is polled between every step and every
  20 ms of every wait;
* if the game window loses focus the macro pauses itself and releases every held
  key, so alt-tabbing out is always safe;
* every exit path - stop, error, time limit - runs `release_all()`.
"""

from __future__ import annotations

import json
import os
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from . import win_input
from .backends import PAD_BUTTONS, Backend, make_backend
from .screen import PROJECT_ROOT, Detect, load_detects

POLL = 0.02

KEY_VERBS = {"key", "tap", "keydown", "keyup"}
MOUSE_VERBS = {"mouse", "click", "mousedown", "mouseup"}
PAD_VERBS = {"button", "buttondown", "buttonup"}
PLAIN_VERBS = {
    "wait", "sleep", "move", "look", "wheel", "stick", "trigger",
    "wait_for", "wait_until_gone", "repeat", "release_all", "log",
}
ALL_VERBS = KEY_VERBS | MOUSE_VERBS | PAD_VERBS | PLAIN_VERBS
DETECT_CACHE = 0.4  # seconds a guard-detect result stays valid


class Stopped(Exception):
    """Raised internally when the stop hotkey or stop event fires."""


@dataclass
class Config:
    window_title: str = ""
    backend: str = "keyboard"
    stop_key: str = "f12"
    pause_key: str = "f11"
    require_foreground: bool = True
    countdown: float = 5.0
    jitter: float = 0.08
    max_loops: int = 0        # 0 = unlimited
    max_minutes: float = 0.0  # 0 = unlimited
    guard_detect: str = ""    # only act while this detect is on screen
    keys: dict[str, str] = field(default_factory=dict)
    vars: dict[str, float] = field(default_factory=dict)
    setup: list[dict] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)
    detect: dict[str, dict] = field(default_factory=dict)
    base_dir: str = PROJECT_ROOT

    @classmethod
    def load(cls, path: str) -> "Config":
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        return cls.from_dict(raw)

    @classmethod
    def from_dict(cls, raw: dict, base_dir: str = PROJECT_ROOT) -> "Config":
        known = {f for f in cls.__dataclass_fields__ if f != "base_dir"}
        unknown = set(raw) - known - {"comment", "_comment", "notes"}
        if unknown:
            raise ValueError(f"設定に未知のキーがあります: {', '.join(sorted(unknown))}")
        data = {k: v for k, v in raw.items() if k in known}
        # relative template paths in a config resolve against the project root
        return cls(**data, base_dir=base_dir)

    def to_json(self) -> str:
        raw = {f: getattr(self, f) for f in self.__dataclass_fields__ if f != "base_dir"}
        return json.dumps(raw, ensure_ascii=False, indent=2)


class Runner:
    def __init__(
        self,
        config: Config,
        backend: Backend | None = None,
        log: Callable[[str], None] = print,
        stop_event: threading.Event | None = None,
    ):
        self.cfg = config
        self.log = log
        self.stop_event = stop_event or threading.Event()
        self.backend = backend or make_backend(config.backend, log)
        self.detects: dict[str, Detect] = load_detects(config.detect, config.base_dir)
        self.loops_done = 0
        self.started_at = 0.0
        self.state = "待機中"
        self._paused = False
        self._pause_key_was_down = False
        self._warned_focus = False
        self._warned_scene = False
        self._detect_last = True
        self._detect_at = 0.0

    # --- safety ------------------------------------------------------------

    def _hotkey(self, key: str) -> bool:
        try:
            return bool(key) and win_input.is_key_pressed(key)
        except Exception:
            return False

    def _game_focused(self) -> bool:
        if not self.cfg.require_foreground or not self.cfg.window_title:
            return True
        return self.cfg.window_title.lower() in win_input.foreground_window_title().lower()

    def _scene_ok(self) -> bool:
        """Is the guard detect (e.g. the in-mission HUD) currently on screen?

        Cached for DETECT_CACHE seconds: _guard runs every 20 ms, a screen grab
        does not need to.  A detection error is deliberately not swallowed - a
        macro that cannot tell whether it is in a mission must not keep moving.
        """
        if not self.cfg.guard_detect:
            return True
        now = time.monotonic()
        if now - self._detect_at < DETECT_CACHE:
            return self._detect_last
        self._detect_at = now
        self._detect_last = self._detect(self.cfg.guard_detect).seen()
        return self._detect_last

    def _guard(self) -> None:
        """Poll stop / pause / focus / scene.  Blocks while held.  Raises Stopped."""
        while True:
            if self.stop_event.is_set() or self._hotkey(self.cfg.stop_key):
                self.stop_event.set()
                raise Stopped()

            pause_down = self._hotkey(self.cfg.pause_key)
            if pause_down and not self._pause_key_was_down:
                self._paused = not self._paused
                self.log(f"{'⏸ 一時停止' if self._paused else '▶ 再開'} ({self.cfg.pause_key})")
                if self._paused:
                    self.backend.release_all()
            self._pause_key_was_down = pause_down

            focused = self._game_focused()
            if focused and self._warned_focus:
                self.log("ゲームウィンドウに戻りました - 再開します")
                self._warned_focus = False
            elif not focused and not self._warned_focus:
                self.log("ゲームが最前面にありません - キーを離して待機します")
                self._warned_focus = True
                self.backend.release_all()

            # Skip the screen grab while the game is hidden - nothing to see.
            scene_ok = self._scene_ok() if focused else True
            if scene_ok and self._warned_scene:
                self.log(f"{self.cfg.guard_detect} を検出 - 再開します")
                self._warned_scene = False
            elif not scene_ok and not self._warned_scene:
                self.log(f"{self.cfg.guard_detect} が見えません - キーを離して待機します")
                self._warned_scene = True
                self.backend.release_all()

            if self._paused:
                self.state = "一時停止中"
            elif not focused:
                self.state = "ゲームが最前面にありません"
            elif not scene_ok:
                self.state = "戦闘画面待ち"
            else:
                self.state = "実行中"
                return
            time.sleep(POLL)

    def _sleep(self, seconds: float) -> None:
        """Interruptible sleep.  Time spent paused does not count."""
        remaining = max(0.0, float(seconds))
        while remaining > 0:
            self._guard()
            chunk = min(POLL, remaining)
            time.sleep(chunk)
            remaining -= chunk

    def _jittered(self, seconds: float) -> float:
        if self.cfg.jitter <= 0:
            return seconds
        return max(0.0, seconds * (1.0 + random.uniform(-self.cfg.jitter, self.cfg.jitter)))

    # --- step execution ----------------------------------------------------

    def _key(self, step: dict, field_name: str = "key", default: str | None = None) -> str:
        """Read a key/button from a step, resolving "$name" against config.keys."""
        value = step.get(field_name, default)
        if value is None:
            raise ValueError(f"step に {field_name!r} がありません: {step}")
        value = str(value)
        if value.startswith("$"):
            name = value[1:]
            if name not in self.cfg.keys:
                raise ValueError(
                    f"keys に {name!r} がありません (設定の keys: {', '.join(self.cfg.keys) or 'なし'})"
                )
            return self.cfg.keys[name]
        return value

    def _num(self, step: dict, field_name: str, default: float) -> float:
        """Read a number from a step, resolving "$name" against config.vars.

        The calibration screen writes measured values (how far the mouse must
        move for a 90 degree turn, how long to walk) into `vars`, so the same
        number can drive every step that needs it.
        """
        value = step.get(field_name, default)
        if isinstance(value, str) and value.startswith("$"):
            name = value[1:]
            if name not in self.cfg.vars:
                raise ValueError(
                    f"vars に {name!r} がありません (設定の vars: {', '.join(self.cfg.vars) or 'なし'})"
                )
            value = self.cfg.vars[name]
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{field_name} は数値で書いてください: {value!r}") from None

    def _int(self, step: dict, field_name: str, default: int) -> int:
        return int(self._num(step, field_name, default))

    def _detect(self, name: str) -> Detect:
        if name not in self.detects:
            raise ValueError(f"detect {name!r} が設定にありません (detect: {list(self.detects)})")
        return self.detects[name]

    def _wait_for(self, step: dict, want: bool) -> bool:
        name = step.get("detect") or step.get("name")
        detect = self._detect(name)
        timeout = float(step.get("timeout", 120))
        interval = float(step.get("interval", 0.5))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self._guard()
            if detect.seen() == want:
                waited = timeout - (deadline - time.monotonic())
                self.log(f"  検出: {name} {'あり' if want else 'なし'} ({waited:.1f}s)")
                return True
            self._sleep(interval)
        on_timeout = str(step.get("on_timeout", "continue")).lower()
        message = f"  タイムアウト: {name} を {timeout:.0f}s 待ちました"
        if on_timeout == "stop":
            self.log(message + " → 停止します")
            raise Stopped()
        self.log(message + " → 続行します")
        return False

    def _hold(self, down, up, target, seconds: float) -> None:
        down(target)
        try:
            self._sleep(seconds)
        finally:
            up(target)

    NUMERIC_FIELDS = ("seconds", "hold", "times", "interval", "dx", "dy",
                      "duration", "delta", "x", "y", "value", "timeout")

    def preflight(self) -> None:
        """Validate the whole config before running: unknown verbs, key names
        that cannot be sent, `$name` references with no entry in `keys` / `vars`,
        missing detects.

        Cheap, and it turns a typo that would otherwise surface halfway through
        a run - with keys already held down - into an error message up front.
        """
        if not self.cfg.steps:
            raise ValueError("steps が空です (繰り返す手順を書いてください)")
        self._preflight(self.cfg.setup, "setup")
        self._preflight(self.cfg.steps, "steps")
        if self.cfg.guard_detect:
            self._detect(self.cfg.guard_detect)

    def _preflight(self, steps: list[dict], path: str) -> None:
        if not isinstance(steps, list):
            raise ValueError(f"{path} はリストで書いてください")
        for index, step in enumerate(steps):
            where = f"{path}[{index}]"
            if not isinstance(step, dict):
                raise ValueError(f"{where}: step は辞書で書いてください: {step!r}")
            do = str(step.get("do", "")).strip().lower()
            try:
                if do not in ALL_VERBS:
                    raise ValueError(
                        f"未知の step: {step.get('do')!r} (使える: {', '.join(sorted(ALL_VERBS))})"
                    )
                if do in KEY_VERBS:
                    win_input.validate_key(self._key(step))
                elif do in MOUSE_VERBS:
                    win_input.validate_button(self._key(step, "button", "left"))
                elif do in PAD_VERBS:
                    button = self._key(step, "button")
                    if button.strip().lower() not in PAD_BUTTONS:
                        raise ValueError(f"未知のパッドボタン: {button!r}")
                elif do in ("wait_for", "wait_until_gone"):
                    self._detect(step.get("detect") or step.get("name"))
                for field_name in self.NUMERIC_FIELDS:
                    if field_name in step:
                        self._num(step, field_name, 0)
            except Exception as exc:
                raise ValueError(f"{where}: {exc}") from exc
            # recursed separately so the nested path is not prefixed twice
            if do == "repeat":
                self._preflight(step.get("steps", []), f"{where}.steps")

    def run_steps(self, steps: list[dict], depth: int = 0) -> None:
        for step in steps:
            self._guard()
            self.run_step(step, depth)

    def run_step(self, step: dict, depth: int = 0) -> None:
        if not isinstance(step, dict):
            raise ValueError(f"step は辞書で書いてください: {step!r}")
        do = str(step.get("do", "")).strip().lower()
        pad = "  " * depth
        note = step.get("note")
        if note:
            self.log(f"{pad}- {note}")

        if do in ("wait", "sleep"):
            seconds = self._jittered(self._num(step, "seconds", 1.0))
            self._sleep(seconds)

        elif do in ("key", "tap"):
            key = self._key(step)
            hold = self._jittered(self._num(step, "hold", 0.06))
            times = self._int(step, "times", 1)
            interval = self._num(step, "interval", 0.12)
            for i in range(times):
                self._hold(self.backend.key_down, self.backend.key_up, key, hold)
                if i < times - 1:
                    self._sleep(self._jittered(interval))

        elif do == "keydown":
            self.backend.key_down(self._key(step))
        elif do == "keyup":
            self.backend.key_up(self._key(step))

        elif do in ("mouse", "click"):
            button = self._key(step, "button", "left")
            hold = self._jittered(self._num(step, "hold", 0.06))
            times = self._int(step, "times", 1)
            interval = self._num(step, "interval", 0.1)
            for i in range(times):
                self._hold(self.backend.mouse_down, self.backend.mouse_up, button, hold)
                if i < times - 1:
                    self._sleep(self._jittered(interval))

        elif do == "mousedown":
            self.backend.mouse_down(self._key(step, "button", "left"))
        elif do == "mouseup":
            self.backend.mouse_up(self._key(step, "button", "left"))

        elif do in ("move", "look"):
            self.backend.move(self._int(step, "dx", 0), self._int(step, "dy", 0),
                              self._num(step, "duration", 0.2))
        elif do == "wheel":
            self.backend.wheel(self._int(step, "delta", 120))

        elif do == "button":
            button = self._key(step, "button")
            hold = self._jittered(self._num(step, "hold", 0.08))
            times = self._int(step, "times", 1)
            interval = self._num(step, "interval", 0.12)
            for i in range(times):
                self._hold(self.backend.button_down, self.backend.button_up, button, hold)
                if i < times - 1:
                    self._sleep(self._jittered(interval))
        elif do == "buttondown":
            self.backend.button_down(self._key(step, "button"))
        elif do == "buttonup":
            self.backend.button_up(self._key(step, "button"))

        elif do == "stick":
            which = step.get("which", "left")
            self.backend.stick(which, self._num(step, "x", 0), self._num(step, "y", 0))
            duration = self._num(step, "duration", 0)
            if duration:
                self._sleep(duration)
                if step.get("release", True):
                    self.backend.stick(which, 0.0, 0.0)
        elif do == "trigger":
            which = step.get("which", "right")
            self.backend.trigger(which, self._num(step, "value", 1.0))
            duration = self._num(step, "duration", 0)
            if duration:
                self._sleep(duration)
                if step.get("release", True):
                    self.backend.trigger(which, 0.0)

        elif do == "wait_for":
            self._wait_for(step, want=True)
        elif do == "wait_until_gone":
            self._wait_for(step, want=False)

        elif do == "repeat":
            times = self._int(step, "times", 1)
            for i in range(times):
                self._guard()
                self.run_steps(step.get("steps", []), depth + 1)

        elif do == "release_all":
            self.backend.release_all()

        elif do == "log":
            self.log(f"{pad}{step.get('text', '')}")

        else:
            raise ValueError(f"未知の step: {step.get('do')!r} (step={step})")

    # --- main loop ---------------------------------------------------------

    def stats(self) -> dict:
        """Snapshot for the UI.  Safe to call from another thread."""
        elapsed = (time.monotonic() - self.started_at) if self.started_at else 0.0
        return {
            "loops": self.loops_done,
            "elapsed": elapsed,
            "state": self.state,
            "running": not self.stop_event.is_set(),
        }

    def _budget_exhausted(self) -> str | None:
        if self.cfg.max_loops and self.loops_done >= self.cfg.max_loops:
            return f"指定回数 {self.cfg.max_loops} 周が終わりました"
        if self.cfg.max_minutes:
            elapsed = (time.monotonic() - self.started_at) / 60
            if elapsed >= self.cfg.max_minutes:
                return f"制限時間 {self.cfg.max_minutes:.0f} 分に達しました"
        return None

    def run(self) -> int:
        self.started_at = time.monotonic()
        self.log(f"バックエンド: {self.backend.name} / 停止: {self.cfg.stop_key} / 一時停止: {self.cfg.pause_key}")
        if self.cfg.window_title:
            self.log(f"対象ウィンドウ: {self.cfg.window_title!r}"
                     + ("" if self.cfg.require_foreground else " (最前面チェックなし)"))
        try:
            self.preflight()
            self.log("設定チェック OK")
            self.state = "開始待ち"
            for remaining in range(int(self.cfg.countdown), 0, -1):
                if self.stop_event.is_set():
                    raise Stopped()
                self.log(f"開始まで {remaining}...  ゲーム画面をアクティブにしてください")
                time.sleep(1)

            if self.cfg.setup:
                self.log("初期手順を実行します")
                self.run_steps(self.cfg.setup)

            while True:
                reason = self._budget_exhausted()
                if reason:
                    self.log(f"完了: {reason}")
                    break
                self.loops_done += 1
                elapsed = (time.monotonic() - self.started_at) / 60
                self.log(f"=== {self.loops_done} 周目 (経過 {elapsed:.1f} 分) ===")
                self.run_steps(self.cfg.steps)
        except Stopped:
            self.log(f"■ 停止しました ({self.loops_done} 周完了)")
        except Exception as exc:
            self.log(f"■ エラーで停止: {type(exc).__name__}: {exc}")
            raise
        finally:
            self.state = "停止"
            self.backend.release_all()
            self.stop_event.set()
        return self.loops_done


def run_config(path: str, log: Callable[[str], None] = print, **overrides: Any) -> int:
    cfg = Config.load(path)
    for key, value in overrides.items():
        if value is not None:
            setattr(cfg, key, value)
    return Runner(cfg, log=log).run()
