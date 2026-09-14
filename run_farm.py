#!/usr/bin/env python3
"""コマンドラインからマクロを動かす（Streamlit を使わずに設定を確認したいとき用）。

    python run_farm.py --config configs/edf6_ranger_sweep.json --dry-run --loops 2
    python run_farm.py --config configs/edf6_ranger_sweep.json
"""

from __future__ import annotations

import argparse
import sys
import time

from edf6_farm import Config, Runner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="EDF6 アーマー回収マクロ")
    parser.add_argument("--config", default="configs/edf6_ranger_sweep.json", help="設定 JSON のパス")
    parser.add_argument("--dry-run", action="store_true", help="実際には入力を送らず、手順だけ表示する")
    parser.add_argument("--loops", type=int, default=None, help="周回数の上限 (0 で無制限)")
    parser.add_argument("--minutes", type=float, default=None, help="実行時間の上限（分, 0 で無制限）")
    parser.add_argument("--countdown", type=float, default=None, help="開始までの秒数")
    parser.add_argument("--no-guard-detect", action="store_true",
                        help="画面認識による戦闘中チェックを無効にする（テンプレート未作成時）")
    args = parser.parse_args(argv)

    cfg = Config.load(args.config)
    if args.dry_run:
        # 素振り確認なので、実入力・最前面チェック・画面認識はすべて外す
        cfg.backend = "dry"
        cfg.require_foreground = False
        cfg.guard_detect = ""
        cfg.countdown = min(cfg.countdown, 1)
    if args.no_guard_detect:
        cfg.guard_detect = ""
    if args.loops is not None:
        cfg.max_loops = args.loops
    if args.minutes is not None:
        cfg.max_minutes = args.minutes
    if args.countdown is not None:
        cfg.countdown = args.countdown

    def log(text: str) -> None:
        print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)

    runner = Runner(cfg, log=log)
    try:
        runner.run()
    except KeyboardInterrupt:
        log("Ctrl+C で中断しました")
        return 130
    except Exception as exc:
        log(f"失敗: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
