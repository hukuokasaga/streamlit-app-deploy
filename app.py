"""EDF6 アーマー回収マクロの操作パネル。

    streamlit run app.py

ゲームを動かす PC 上で起動してください（Windows）。開始ボタンを押したあとは
ブラウザを離れてゲームをアクティブにして構いません。マクロは別スレッドで動き続け、
F12（緊急停止）/ F11（一時停止）はゲームが最前面でも効きます。
"""

from __future__ import annotations

import glob
import json
import os
import threading
import time
from collections import deque
from datetime import datetime

import streamlit as st

from edf6_farm import Config, Runner
from edf6_farm.backends import make_backend
from edf6_farm.screen import PROJECT_ROOT, Detect, grab
from edf6_farm.win_input import IS_WINDOWS, foreground_window_title, screen_size

CONFIG_DIR = os.path.join(PROJECT_ROOT, "configs")
TEMPLATE_DIR = os.path.join(PROJECT_ROOT, "templates")
LOG_LINES = 400

st.set_page_config(page_title="EDF6 アーマー回収マクロ", page_icon="🎖", layout="wide")


# --- session state -----------------------------------------------------------

def _state():
    ss = st.session_state
    ss.setdefault("log", deque(maxlen=LOG_LINES))
    ss.setdefault("runner", None)
    ss.setdefault("thread", None)
    ss.setdefault("stop_event", None)
    ss.setdefault("last_error", "")
    ss.setdefault("capture", None)
    return ss


def make_logger(buffer: deque):
    """ログ用の deque を閉じ込めた書き込み関数を返す。

    マクロは別スレッドで動くので、そこから st.session_state を触ってはいけない
    （ScriptRunContext がなく、書き込みが UI に届かない）。deque 自体を渡す。
    """

    def write(text: str) -> None:
        buffer.append(f"{datetime.now():%H:%M:%S}  {text}")

    return write


def log_line(text: str) -> None:
    make_logger(_state()["log"])(text)


def is_running() -> bool:
    thread = _state()["thread"]
    return bool(thread and thread.is_alive())


def screen_ready() -> tuple[bool, str]:
    """画面認識に必要な mss / opencv が入っているか。"""
    try:
        import cv2  # noqa: F401
        import mss  # noqa: F401
    except ImportError as exc:
        return False, str(exc)
    return True, ""


def config_files() -> list[str]:
    return sorted(glob.glob(os.path.join(CONFIG_DIR, "*.json")))


# --- macro thread ------------------------------------------------------------

def start_macro(path: str, *, dry_run: bool, max_loops: int, max_minutes: float,
                countdown: float, use_detect: bool) -> None:
    ss = _state()
    ss["last_error"] = ""
    write = make_logger(ss["log"])  # ワーカースレッドから使うので session_state に触らない
    try:
        cfg = Config.load(path)
    except Exception as exc:
        ss["last_error"] = f"設定を読めません: {exc}"
        return

    cfg.max_loops = max_loops
    cfg.max_minutes = max_minutes
    cfg.countdown = countdown
    if dry_run:
        cfg.backend = "dry"
        cfg.require_foreground = False
        cfg.guard_detect = ""
    elif not use_detect:
        cfg.guard_detect = ""

    stop_event = threading.Event()
    try:
        backend = make_backend(cfg.backend, write)
        runner = Runner(cfg, backend=backend, log=write, stop_event=stop_event)
        runner.preflight()
    except Exception as exc:
        ss["last_error"] = str(exc)
        write(f"■ 開始できません: {exc}")
        return

    def worker() -> None:
        try:
            runner.run()
        except Exception as exc:  # run() の finally で release_all 済み
            write(f"■ 異常終了: {type(exc).__name__}: {exc}")

    thread = threading.Thread(target=worker, name="edf6-macro", daemon=True)
    ss.update(runner=runner, stop_event=stop_event, thread=thread)
    write(f"▶ 開始: {os.path.basename(path)}" + ("（dry-run）" if dry_run else ""))
    thread.start()


def stop_macro() -> None:
    ss = _state()
    if ss["stop_event"]:
        ss["stop_event"].set()
        log_line("■ 画面から停止しました")


# --- header ------------------------------------------------------------------

_state()
st.title("🎖 EDF6 アーマー回収マクロ")
st.caption("ミッション中の回収巡回だけを自動化します。出撃・撤退は手動で行ってください。")

st.warning(
    "**オフライン（ひとりでプレイ）専用です。** オンライン部屋では他のプレイヤーに影響するため使わないでください。  \n"
    "**緊急停止は F12**（ゲームが最前面でも効きます）／**一時停止は F11**。"
    "ゲーム以外のウィンドウが前に出た場合も自動で停止して待機します。"
)

if not IS_WINDOWS:
    st.error(
        "この OS では実際のキー入力を送れません（SendInput は Windows 専用）。"
        "**dry-run** で手順の確認だけできます。実運用はゲームが動いている Windows PC で起動してください。"
    )

run_tab, config_tab, detect_tab = st.tabs(["▶ 実行", "⚙ 設定", "🖥 画面認識セットアップ"])


# --- tab: 実行 ---------------------------------------------------------------

with run_tab:
    files = config_files()
    if not files:
        st.error(f"設定ファイルがありません: {CONFIG_DIR}/*.json")
        st.stop()

    left, right = st.columns([2, 3])

    with left:
        path = st.selectbox("設定ファイル", files, format_func=os.path.basename,
                            disabled=is_running())
        dry_run = st.checkbox("dry-run（実際には入力を送らず手順だけ確認）",
                              value=not IS_WINDOWS, disabled=is_running())
        use_detect = st.checkbox("画面認識で戦闘中だけ動かす", value=True,
                                 disabled=is_running() or dry_run,
                                 help="テンプレート画像が未作成のうちは外してください")
        max_loops = st.number_input("周回数の上限（0 = 無制限）", 0, 10_000, 0, disabled=is_running())
        max_minutes = st.number_input("時間の上限（分, 0 = 無制限）", 0.0, 600.0, 0.0, step=5.0,
                                      disabled=is_running())
        countdown = st.number_input("開始までの秒数（ゲームに切り替える猶予）", 0.0, 60.0, 5.0,
                                    disabled=is_running())

        start_col, stop_col = st.columns(2)
        start_col.button("▶ 開始", type="primary", disabled=is_running(), use_container_width=True,
                         on_click=start_macro, args=(path,),
                         kwargs=dict(dry_run=dry_run, max_loops=int(max_loops),
                                     max_minutes=float(max_minutes), countdown=float(countdown),
                                     use_detect=use_detect))
        stop_col.button("■ 停止", disabled=not is_running(), use_container_width=True,
                        on_click=stop_macro)

        if _state()["last_error"]:
            st.error(_state()["last_error"])

    with right:
        runner = _state()["runner"]
        stats = runner.stats() if runner else {"loops": 0, "elapsed": 0.0, "state": "未実行"}
        cols = st.columns(3)
        cols[0].metric("周回数", stats["loops"])
        cols[1].metric("経過時間", f"{stats['elapsed'] / 60:.1f} 分")
        cols[2].metric("状態", stats["state"] if is_running() else "停止")

        if IS_WINDOWS:
            st.caption(f"最前面のウィンドウ: `{foreground_window_title() or '(不明)'}`")

        st.markdown("**ログ**")
        with st.container(height=360):
            lines = list(_state()["log"])
            st.code("\n".join(lines[-LOG_LINES:]) if lines else "（まだログはありません）", language=None)

        auto = st.checkbox("画面を自動更新する", value=True)

    if is_running() and auto:
        time.sleep(1.0)
        st.rerun()


# --- tab: 設定 ---------------------------------------------------------------

with config_tab:
    st.markdown(
        "キー配置・巡回の秒数・視点を回す量（`move` の `dx`）をここで調整します。"
        "`\"key\": \"$forward\"` は `keys` の項目を参照します。"
    )
    edit_path = st.selectbox("編集する設定ファイル", config_files(), format_func=os.path.basename,
                             key="edit_path")
    with open(edit_path, "r", encoding="utf-8") as fh:
        current = fh.read()

    text = st.text_area("設定 (JSON)", value=current, height=460, key=f"editor::{edit_path}")

    check_col, save_col, _ = st.columns([1, 1, 4])
    if check_col.button("設定を検証", use_container_width=True):
        try:
            cfg = Config.from_dict(json.loads(text))
            cfg.guard_detect = ""  # 画像なしでも手順だけ検証できるように
            Runner(cfg, backend=make_backend("dry", lambda *_: None), log=lambda *_: None).preflight()
            st.success("OK: JSON もステップも問題ありません")
            if cfg.keys:
                st.caption("キー割り当て: " + " / ".join(f"`${k}` → `{v}`" for k, v in cfg.keys.items()))
        except Exception as exc:
            st.error(f"{type(exc).__name__}: {exc}")

    if save_col.button("保存", type="primary", use_container_width=True, disabled=is_running()):
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            st.error(f"JSON が壊れています: {exc}")
        else:
            with open(edit_path, "w", encoding="utf-8") as fh:
                fh.write(text)
            st.success(f"保存しました: {os.path.basename(edit_path)}")


# --- tab: 画面認識セットアップ -------------------------------------------------

with detect_tab:
    ready, why = screen_ready()
    if not ready:
        st.error(
            "画面認識には mss と opencv が必要です。ゲームが動いている PC で次を実行してください:\n\n"
            "```\npip install -r requirements-local.txt\n```\n\n"
            f"（{why}）"
        )
    else:
        import cv2

        st.markdown(
            "**戦闘中だけ画面に出ているもの**（レーダーの枠、アーマーゲージの見出しなど、"
            "数字のように変化しない部分）を切り取って保存します。"
            "マクロはこれが見えている間だけ動きます。"
        )
        width, height = screen_size()
        if width:
            st.caption(f"画面サイズ: {width} x {height}")

        cfg_for_region = None
        try:
            cfg_for_region = Config.load(os.path.join(CONFIG_DIR, "edf6_armor_sweep.json"))
        except Exception:
            pass
        default = (cfg_for_region.detect.get("in_mission", {}).get("region")
                   if cfg_for_region else None) or [24, 24, 360, 140]

        c = st.columns(4)
        x = c[0].number_input("X", 0, 10_000, int(default[0]))
        y = c[1].number_input("Y", 0, 10_000, int(default[1]))
        w = c[2].number_input("幅", 8, 10_000, int(default[2]))
        h = c[3].number_input("高さ", 8, 10_000, int(default[3]))
        region = (int(x), int(y), int(w), int(h))

        delay = st.slider("キャプチャまでの待ち時間（秒）", 0, 15, 5,
                          help="ボタンを押してからゲーム画面に切り替える猶予です")

        shot_col, full_col = st.columns(2)
        if shot_col.button("この範囲をキャプチャ", type="primary", use_container_width=True):
            with st.spinner(f"{delay} 秒後に撮影します。ゲーム画面に切り替えてください..."):
                time.sleep(delay)
                _state()["capture"] = (grab(region), region)
        if full_col.button("画面全体を確認（座標さがし用）", use_container_width=True):
            with st.spinner(f"{delay} 秒後に撮影します..."):
                time.sleep(delay)
                _state()["capture"] = (grab(None), None)

        captured = _state()["capture"]
        if captured is not None:
            image, shot_region = captured
            st.image(cv2.cvtColor(image, cv2.COLOR_BGR2RGB),
                     caption=f"範囲: {shot_region or '画面全体'}",
                     use_container_width=shot_region is None)
            if shot_region is not None:
                name = st.text_input("保存するファイル名", "in_mission.png")
                if st.button("templates/ に保存"):
                    os.makedirs(TEMPLATE_DIR, exist_ok=True)
                    out = os.path.join(TEMPLATE_DIR, name)
                    cv2.imwrite(out, image)
                    st.success(
                        f"保存しました: templates/{name}\n\n"
                        f"設定の `detect.in_mission` を `\"region\": {list(shot_region)}` に合わせてください。"
                    )

        st.divider()
        st.markdown("**一致スコアの確認** — 戦闘中に 0.9 以上、メニューや街の画面で 0.5 未満になれば良い設定です。")
        template = st.text_input("テンプレート画像", "templates/in_mission.png", key="score_template")
        if st.button("今のスコアを測る"):
            with st.spinner(f"{delay} 秒後に測定します。確認したい画面を出してください..."):
                time.sleep(delay)
                try:
                    detect = Detect.from_dict("preview", {"region": list(region), "template": template})
                    score = detect.score()
                except Exception as exc:
                    st.error(f"{type(exc).__name__}: {exc}")
                else:
                    st.metric("一致スコア", f"{score:.3f}")
                    st.progress(min(max(score, 0.0), 1.0))
