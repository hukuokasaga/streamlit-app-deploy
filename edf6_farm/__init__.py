"""EDF6 のアーマー集めを補助する入力マクロ。

使い方は docs/EDF6_ARMOR.md を参照してください。
"""

from .backends import make_backend
from .runner import Config, Runner, Stopped, run_config
from .screen import Detect, grab, load_detects

__all__ = [
    "Config",
    "Detect",
    "Runner",
    "Stopped",
    "grab",
    "load_detects",
    "make_backend",
    "run_config",
]
