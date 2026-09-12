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
from edf6_farm.win_input import (
    IS_WINDOWS,
    foreground_window_title,
    screen_size,
    validate_key,
)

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
    ss.setdefault("key_test", None)   # 調整タブ: 直前に試したキー (動作, キー)
    ss.setdefault("turn_test", None)  # 調整タブ: 直前に送った回転量と回数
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


# --- 設定ファイルの部分更新（調整タブ用） ---------------------------------------

def update_config(path: str, section: str, key: str, value) -> None:
    """設定ファイルの 1 項目だけを書き換える。

    JSON をそのまま読み書きするので、notes や各ステップの note、手で入れた
    コメント用の項目はそのまま残る。
    """
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    data.setdefault(section, {})[key] = value
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def config_value(path: str, section: str, key: str, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh).get(section, {}).get(key, default)
    except Exception:
        return default


# --- 実機に 1 回だけ入力を送る（調整タブ用） -----------------------------------

def game_focused(path: str) -> tuple[bool, str]:
    """設定の window_title と今の最前面ウィンドウが一致しているか。"""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            title = str(json.load(fh).get("window_title", "") or "")
    except Exception:
        title = ""
    current = foreground_window_title()
    if not title:
        return True, current
    return title.lower() in current.lower(), current


def countdown_then(seconds: float, label: str):
    """カウントダウンを表示してから呼び出し側の処理に戻る。"""
    placeholder = st.empty()
    for remaining in range(int(seconds), 0, -1):
        placeholder.info(f"{remaining} 秒後に{label}。**ゲーム画面に切り替えてください**")
        time.sleep(1)
    placeholder.empty()


def send_test_key(path: str, key: str, hold: float = 1.0, delay: float = 3.0) -> str:
    """キーを 1 回だけ押してみる。エラーがあればその文言を返す（空なら成功）。"""
    try:
        backend = make_backend("keyboard", lambda *_: None)
        validate_key(key)
    except Exception as exc:
        return str(exc)

    countdown_then(delay, f"「{key}」を {hold:.0f} 秒押します")
    focused, current = game_focused(path)
    if not focused:
        return (f"ゲームが最前面にありません（今は `{current or '不明'}`）。"
                "誤入力を防ぐため送信しませんでした。")
    try:
        backend.key_down(key)
        time.sleep(hold)
    except Exception as exc:
        return str(exc)
    finally:
        backend.release_all()
    return ""


def send_test_turns(path: str, dx: int, times: int, delay: float = 3.0) -> str:
    """視点を dx ずつ times 回まわす。エラーがあればその文言を返す。"""
    backend = make_backend("keyboard", lambda *_: None)
    countdown_then(delay, f"視点を {dx} ずつ {times} 回まわします")
    focused, current = game_focused(path)
    if not focused:
        return (f"ゲームが最前面にありません（今は `{current or '不明'}`）。"
                "誤入力を防ぐため送信しませんでした。")
    try:
        for _ in range(times):
            backend.move(int(dx), 0, 0.4)
            time.sleep(0.5)
    except Exception as exc:
        return str(exc)
    return ""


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

run_tab, calib_tab, config_tab, detect_tab = st.tabs(
    ["▶ 実行", "🎯 調整", "⚙ 設定", "🖥 画面認識セットアップ"]
)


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


# --- tab: 調整（キャリブレーション） --------------------------------------------

ACTIONS = [
    ("forward", "前進"),
    ("back", "後退"),
    ("left", "左に移動"),
    ("right", "右に移動"),
    ("roll", "ローリング（回避）"),
    ("reload", "リロード"),
]

with calib_tab:
    st.markdown(
        "実際にキーを送ってみて、**あなたの EDF6 のキー配置と視点の回転量をこの場で確定**します。"
        "EDF6 の初期キー配置は環境によって異なるため、ここで実機から決めるのが確実です。"
        "あとでゲーム側の設定を変えたときも、同じ手順でやり直せます。"
    )

    calib_path = st.selectbox("書き込む設定ファイル", config_files(),
                              format_func=os.path.basename, key="calib_path")
    can_send = IS_WINDOWS and not is_running()
    if not IS_WINDOWS:
        st.info("この OS では実入力を送れないため、調整は Windows PC 上で行ってください。")
    elif is_running():
        st.info("マクロの実行中は調整できません。先に実行タブで停止してください。")

    st.divider()
    st.subheader("1. キー配置を確定する")

    with open(calib_path, "r", encoding="utf-8") as fh:
        keys_now = json.load(fh).get("keys", {})

    st.caption("いまの設定: " + (" / ".join(f"{label}=`{keys_now.get(name, '未設定')}`"
                                           for name, label in ACTIONS) or "なし"))

    pick_col, key_col = st.columns([2, 1])
    action = pick_col.selectbox("確かめる動作", ACTIONS, format_func=lambda a: a[1],
                                key="calib_action")
    trial_key = key_col.text_input("試すキー", value=keys_now.get(action[0], ""),
                                   key=f"trial::{action[0]}")

    if st.button(f"3 秒後に「{trial_key}」を 1 秒押す", type="primary",
                 disabled=not can_send or not trial_key, use_container_width=True):
        error = send_test_key(calib_path, trial_key.strip())
        _state()["key_test"] = None if error else (action[0], action[1], trial_key.strip())
        if error:
            st.error(error)

    pending = _state()["key_test"]
    if pending:
        name, label, key = pending
        st.info(f"「{key}」を押しました。ゲーム内でキャラクターは **{label}** しましたか？")
        yes_col, no_col = st.columns(2)
        if yes_col.button("はい → このキーを保存", type="primary", use_container_width=True):
            update_config(calib_path, "keys", name, key)
            _state()["key_test"] = None
            st.success(f"{label} = `{key}` を保存しました")
            st.rerun()
        if no_col.button("いいえ → 別のキーを試す", use_container_width=True):
            _state()["key_test"] = None
            st.rerun()

    st.divider()
    st.subheader("2. 視点の回転量を実測する")
    st.markdown(
        "マウス感度と解像度によって「視点を 90 度回すのに必要なマウス移動量」は変わります。"
        "一定量ずつ回して**ちょうど 1 周するまでの回数**を数えれば、感度の数値を知らなくても確定できます。"
    )

    trial_col, times_col = st.columns(2)
    trial_dx = trial_col.number_input("1 回あたりの移動量", 50, 20_000, 600, step=50)
    trial_times = times_col.number_input("送る回数", 1, 64, 8)

    if st.button(f"3 秒後に {trial_dx} ずつ {trial_times} 回まわす", type="primary",
                 disabled=not can_send, use_container_width=True):
        error = send_test_turns(calib_path, int(trial_dx), int(trial_times))
        _state()["turn_test"] = None if error else int(trial_dx)
        if error:
            st.error(error)

    if _state()["turn_test"]:
        dx = _state()["turn_test"]
        st.info(f"{dx} ずつ回しました。**ちょうど 1 周（360 度）するのに何回かかりましたか？**")
        laps = st.number_input("1 周にかかった回数", 1.0, 200.0, float(trial_times), step=0.5)
        turn90 = round(dx * laps / 4)
        st.metric("90 度ぶんの移動量", turn90, help="1 回あたりの移動量 × 1 周の回数 ÷ 4")
        if st.button("この値を vars.turn90 に保存", type="primary"):
            update_config(calib_path, "vars", "turn90", turn90)
            _state()["turn_test"] = None
            st.success(f"turn90 = {turn90} を保存しました")
            st.rerun()

    st.divider()
    st.subheader("3. 巡回の距離感")
    st.caption("実際に走らせてみて、狭い／広すぎると感じたらここで直せます（保存すると次の周から反映）。")
    with open(calib_path, "r", encoding="utf-8") as fh:
        vars_now = json.load(fh).get("vars", {})
    tune = {
        "advance": ("1 辺を進む秒数", 0.5, 15.0, 0.5),
        "roll_interval": ("ローリングの間隔（秒）", 0.2, 5.0, 0.1),
        "strafe": ("左右に振る秒数", 0.1, 5.0, 0.1),
    }
    cols = st.columns(len(tune))
    for col, (name, (label, low, high, step)) in zip(cols, tune.items()):
        value = col.number_input(label, low, high, float(vars_now.get(name, low)), step=step,
                                 key=f"tune::{name}")
        if col.button("保存", key=f"save::{name}", use_container_width=True, disabled=is_running()):
            update_config(calib_path, "vars", name, value)
            st.success(f"{name} = {value}")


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

        target_path = st.selectbox("書き込む設定ファイル", config_files(),
                                   format_func=os.path.basename, key="detect_path")
        default = (config_value(target_path, "detect", "in_mission", {}) or {}).get(
            "region") or [24, 24, 360, 140]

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
                threshold = st.slider("一致の閾値", 0.50, 0.99,
                                      float((config_value(target_path, "detect", "in_mission", {})
                                             or {}).get("threshold", 0.85)), step=0.01)
                if st.button("templates/ に保存して設定に書き込む", type="primary",
                             disabled=is_running()):
                    os.makedirs(TEMPLATE_DIR, exist_ok=True)
                    cv2.imwrite(os.path.join(TEMPLATE_DIR, name), image)
                    # 解像度に依存する値なので、撮ったその場で設定に書き戻す
                    update_config(target_path, "detect", "in_mission", {
                        "region": list(shot_region),
                        "template": f"templates/{name}",
                        "threshold": round(threshold, 2),
                    })
                    st.success(
                        f"templates/{name} に保存し、{os.path.basename(target_path)} の "
                        f"`detect.in_mission` を region={list(shot_region)} / threshold={threshold:.2f} "
                        "に更新しました。"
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
