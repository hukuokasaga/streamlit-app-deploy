#!/usr/bin/env python3
"""テンプレート画像を撮るコマンドライン版（Streamlit が使えないとき用）。

    # 画面全体を撮って座標を探す
    python tools/capture.py --delay 5 --out templates/full.png

    # 範囲を決めて戦闘中 HUD を切り出す
    python tools/capture.py --region 24 24 360 140 --delay 5 --out templates/in_mission.png

    # いまの一致スコアを測る（閾値の決定用）
    python tools/capture.py --region 24 24 360 140 --score templates/in_mission.png --delay 5
"""

from __future__ import annotations

import argparse
import os
import sys
import time

from edf6_farm.screen import Detect, grab


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="EDF6 マクロ用の画面キャプチャ")
    parser.add_argument("--region", nargs=4, type=int, metavar=("X", "Y", "W", "H"),
                        help="切り取る範囲。省略すると画面全体")
    parser.add_argument("--out", help="保存先 PNG")
    parser.add_argument("--score", help="この画像と今の画面の一致スコアを表示する")
    parser.add_argument("--delay", type=float, default=5.0, help="撮影までの待ち時間（秒）")
    args = parser.parse_args(argv)

    if not args.out and not args.score:
        parser.error("--out か --score のどちらかを指定してください")

    for remaining in range(int(args.delay), 0, -1):
        print(f"\r{remaining} 秒後に撮影します。ゲーム画面を出してください...", end="", flush=True)
        time.sleep(1)
    print("\r" + " " * 50, end="\r")

    region = tuple(args.region) if args.region else None

    if args.score:
        if not region:
            parser.error("--score には --region が必要です")
        detect = Detect.from_dict("preview", {"region": list(region), "template": args.score})
        print(f"一致スコア: {detect.score():.3f}  (戦闘中 0.9 以上 / それ以外 0.5 未満が目安)")
        return 0

    import cv2

    image = grab(region)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    cv2.imwrite(args.out, image)
    print(f"保存しました: {args.out}  ({image.shape[1]}x{image.shape[0]})")
    if region:
        print(f'設定には "region": {list(region)} を書いてください。')
    return 0


if __name__ == "__main__":
    sys.exit(main())
