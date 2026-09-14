"""Screen reading: grab a region and decide which game screen we are on.

The macro uses this so the loop is driven by what is actually on screen (the
result screen appeared, the mission started) instead of by blind sleep timers,
which drift as soon as loading takes a second longer than usual.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_IMPORT_HINT = (
    "画面認識には mss と opencv が必要です:  pip install -r requirements-local.txt"
)


def _deps():
    try:
        import cv2
        import mss
        import numpy as np
    except ImportError as exc:  # pragma: no cover - depends on local install
        raise RuntimeError(f"{_IMPORT_HINT} ({exc})") from exc
    return cv2, mss, np


def grab(region: tuple[int, int, int, int] | None = None):
    """Capture the screen (or `region` as x, y, w, h) and return a BGR array."""
    cv2, mss, np = _deps()
    with mss.mss() as sct:
        if region is None:
            monitor = sct.monitors[1]
        else:
            x, y, w, h = region
            monitor = {"left": int(x), "top": int(y), "width": int(w), "height": int(h)}
        shot = sct.grab(monitor)
    return cv2.cvtColor(np.array(shot), cv2.COLOR_BGRA2BGR)


@dataclass
class Detect:
    """One named thing to look for on screen.

    Either a template match (`template` is a PNG cropped from your own screen)
    or a flat colour check (`color` is [R, G, B] sampled from `region`).
    """

    name: str
    region: tuple[int, int, int, int] | None = None
    template: str | None = None
    threshold: float = 0.85
    color: tuple[int, int, int] | None = None
    tolerance: int = 24

    _tpl: Any = field(default=None, repr=False, compare=False)

    @classmethod
    def from_dict(cls, name: str, spec: dict, base_dir: str = PROJECT_ROOT) -> "Detect":
        region = spec.get("region")
        det = cls(
            name=name,
            region=tuple(region) if region else None,
            template=spec.get("template"),
            threshold=float(spec.get("threshold", 0.85)),
            color=tuple(spec["color"]) if spec.get("color") else None,
            tolerance=int(spec.get("tolerance", 24)),
        )
        if det.template and not os.path.isabs(det.template):
            det.template = os.path.join(base_dir, det.template)
        if not det.template and not det.color:
            raise ValueError(f"detect {name!r}: template か color のどちらかが必要です")
        return det

    def _template_image(self):
        if self._tpl is None:
            cv2, _, _ = _deps()
            if not os.path.exists(self.template or ""):
                raise FileNotFoundError(
                    f"detect {self.name!r}: テンプレート画像がありません: {self.template}\n"
                    f"  python tools/capture.py --region X Y W H --out {self.template} で作れます"
                )
            img = cv2.imread(self.template, cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError(f"テンプレート画像を読めません: {self.template}")
            self._tpl = img
        return self._tpl

    def score(self) -> float:
        """0.0-1.0 confidence that this thing is currently on screen."""
        cv2, _, np = _deps()
        shot = grab(self.region)
        if self.color is not None:
            mean = shot.reshape(-1, 3).mean(axis=0)  # BGR
            want = np.array([self.color[2], self.color[1], self.color[0]], dtype=float)
            distance = float(np.abs(mean - want).max())
            return max(0.0, 1.0 - distance / max(self.tolerance, 1))
        tpl = self._template_image()
        if shot.shape[0] < tpl.shape[0] or shot.shape[1] < tpl.shape[1]:
            raise ValueError(
                f"detect {self.name!r}: region がテンプレートより小さいです "
                f"(region={shot.shape[1]}x{shot.shape[0]}, template={tpl.shape[1]}x{tpl.shape[0]})"
            )
        result = cv2.matchTemplate(shot, tpl, cv2.TM_CCOEFF_NORMED)
        return float(result.max())

    def seen(self) -> bool:
        return self.score() >= (self.threshold if self.color is None else 0.5)


def load_detects(specs: dict[str, dict], base_dir: str = PROJECT_ROOT) -> dict[str, Detect]:
    return {name: Detect.from_dict(name, spec, base_dir) for name, spec in (specs or {}).items()}
